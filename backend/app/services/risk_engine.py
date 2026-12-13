from datetime import date, timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    DemandHistory,
    ForecastModelRun,
    ForecastPoint,
    InventoryRecord,
    Order,
    OrderItem,
    Product,
)


def compute_rack_status(
    *,
    is_active: bool,
    quantity_on_hand: int,
    available: int,
    min_threshold: int,
    max_capacity: int,
    coverage_days: Optional[float],
    lead_time_days: int,
    expected_stockout_before_restock: bool,
) -> tuple[str, str, str]:
    """
    Determine 3D rack indicator color, severity, and human-readable label.
    Colors:
      - grey: Empty or inactive
      - red: Predicted stockout (available <= 0 or stockout within lead time / 7d)
      - yellow: Approaching shortage (below threshold or < 14d coverage)
      - blue: Excess inventory (> 85% capacity or > 75d coverage & well above threshold)
      - green: Healthy inventory
    """
    if not is_active or quantity_on_hand <= 0:
        return "grey", "inactive", "Empty / Inactive"

    if available <= 0 or expected_stockout_before_restock or (coverage_days is not None and coverage_days <= max(3.0, lead_time_days * 0.8)):
        return "red", "critical", "Predicted Stockout"

    if available <= min_threshold or (coverage_days is not None and coverage_days <= max(14.0, lead_time_days * 1.8)):
        return "yellow", "high", "Approaching Shortage"

    utilization = quantity_on_hand / max(1, max_capacity)
    if utilization >= 0.85 or (coverage_days is not None and coverage_days >= 75.0 and available > min_threshold * 3):
        return "blue", "excess", "Excess Inventory"

    return "green", "healthy", "Healthy Inventory"


def get_incoming_quantities(db: Session) -> dict[tuple[int, int], int]:
    """Sum incoming order quantities per (warehouse_id, product_id) for open inbound orders."""
    rows = (
        db.query(Order.warehouse_id, OrderItem.product_id, func.sum(OrderItem.quantity))
        .join(OrderItem, OrderItem.order_id == Order.id)
        .filter(Order.direction == "inbound", Order.status.in_(["pending", "confirmed", "in_transit"]))
        .group_by(Order.warehouse_id, OrderItem.product_id)
        .all()
    )
    return {(wh_id, prod_id): int(qty or 0) for wh_id, prod_id, qty in rows}


def get_latest_trained_runs(db: Session) -> dict[int, ForecastModelRun]:
    """Fetch the latest ForecastModelRun per product_id without triggering training."""
    runs = (
        db.query(ForecastModelRun)
        .order_by(ForecastModelRun.product_id.asc(), ForecastModelRun.trained_at.desc(), ForecastModelRun.id.desc())
        .all()
    )
    latest: dict[int, ForecastModelRun] = {}
    for run in runs:
        if run.product_id not in latest:
            latest[run.product_id] = run
    return latest


def get_forecast_points_by_run(db: Session, run_ids: list[int]) -> dict[int, list[ForecastPoint]]:
    if not run_ids:
        return {}
    pts = (
        db.query(ForecastPoint)
        .filter(ForecastPoint.run_id.in_(run_ids), ForecastPoint.kind == "forecast")
        .order_by(ForecastPoint.date.asc())
        .all()
    )
    grouped: dict[int, list[ForecastPoint]] = {}
    for pt in pts:
        grouped.setdefault(pt.run_id, []).append(pt)
    return grouped


def evaluate_inventory_risks(db: Session, warehouse_id: Optional[int] = None) -> list[dict]:
    """
    Compute stockout risk, coverage days, rack color, and restock recommendations
    for all active inventory positions using cached ML forecasts (or explicit heuristic fallback).
    """
    query = db.query(InventoryRecord).filter(InventoryRecord.product_id.isnot(None))
    if warehouse_id is not None:
        query = query.filter(InventoryRecord.warehouse_id == warehouse_id)
    records = query.all()

    incoming_map = get_incoming_quantities(db)
    latest_runs = get_latest_trained_runs(db)
    trained_run_ids = [r.id for r in latest_runs.values() if r.status == "trained"]
    points_map = get_forecast_points_by_run(db, trained_run_ids)

    # Pre-fetch 30-day historical daily average per product for untrained fallback
    recent_cutoff = date.today() - timedelta(days=30)
    hist_rows = (
        db.query(DemandHistory.product_id, func.avg(DemandHistory.quantity))
        .filter(DemandHistory.date >= recent_cutoff)
        .group_by(DemandHistory.product_id)
        .all()
    )
    hist_avg_map = {pid: float(avg_q or 0.0) for pid, avg_q in hist_rows}
    if not hist_avg_map:
        all_hist_rows = (
            db.query(DemandHistory.product_id, func.avg(DemandHistory.quantity))
            .group_by(DemandHistory.product_id)
            .all()
        )
        hist_avg_map = {pid: float(avg_q or 0.0) for pid, avg_q in all_hist_rows}

    today = date.today()
    results: list[dict] = []

    for rec in records:
        product: Product = rec.product
        if product is None or product.is_archived:
            continue
        warehouse = rec.warehouse
        lead_time = product.supplier.lead_time_days if product.supplier else 7
        available = max(0, rec.quantity_on_hand - rec.quantity_reserved)
        incoming = incoming_map.get((rec.warehouse_id, product.id), 0)

        run = latest_runs.get(product.id)
        if run and run.status == "trained" and run.id in points_map:
            pts = points_map[run.id]
            f7 = sum(max(0.0, p.yhat) for p in pts[:7])
            f30 = sum(max(0.0, p.yhat) for p in pts[:30])
            avg_daily = f30 / max(1, min(30, len(pts)))
            calculation_basis = f"trained_ml_{run.model_type}"
        else:
            avg_daily = max(0.5, hist_avg_map.get(product.id, max(1.0, product.min_stock_threshold / 14.0)))
            f7 = round(avg_daily * 7.0, 2)
            f30 = round(avg_daily * 30.0, 2)
            calculation_basis = "heuristic_historical_average (model not trained)"

        # Estimate stockout date accounting for incoming stock arriving after ~lead_time/2
        if not rec.is_active or rec.quantity_on_hand <= 0:
            coverage_days = 0.0
            stockout_date = today
        elif avg_daily > 0.01:
            coverage_days = round(available / avg_daily, 1)
            effective_days = (available + incoming) / avg_daily
            stockout_date = today + timedelta(days=int(round(coverage_days))) if coverage_days <= 180 else None
            # If stock runs out before lead time (and incoming doesn't cover it), mark critical
            stockout_before_restock = coverage_days <= lead_time and (available + incoming) / avg_daily <= (lead_time + 3)
        else:
            coverage_days = 180.0
            stockout_date = None
            stockout_before_restock = False

        rack_color, severity, status_label = compute_rack_status(
            is_active=rec.is_active,
            quantity_on_hand=rec.quantity_on_hand,
            available=available,
            min_threshold=product.min_stock_threshold,
            max_capacity=rec.max_capacity,
            coverage_days=coverage_days,
            lead_time_days=lead_time,
            expected_stockout_before_restock=stockout_before_restock if rec.is_active and rec.quantity_on_hand > 0 else False,
        )

        # Intelligent restocking calculation & plain-language human translation
        lead_time_demand = avg_daily * lead_time
        target_stock = round(avg_daily * 21.0) + product.safety_stock + round(lead_time_demand)
        net_position = available + incoming
        recommended_qty = max(0, int(target_stock - net_position)) if rec.is_active else 0

        trend_dir = run.trend_direction if (run and run.status == "trained") else "stable"

        if not rec.is_active:
            plain_headline = f"{product.name} shelf is currently inactive."
            plain_explanation = "This shelf slot is marked inactive and excluded from active stock alerts."
            action_type = "none"
            reason = "Rack location is marked inactive."
        elif available <= 0:
            plain_headline = f"{product.name} is out of stock right now."
            plain_explanation = f"0 units available. Supplier {product.supplier.name if product.supplier else 'default'} typically takes {lead_time} days to deliver."
            action_type = "create_order" if recommended_qty > 0 else "add_stock"
            reason = (
                f"Stock is depleted while average demand is ~{round(avg_daily, 1)} units/day. "
                f"Ordering {max(recommended_qty, product.min_stock_threshold)} units covers {lead_time}-day delivery and safety buffer."
            )
        elif rack_color == "red":
            days_txt = f"{max(1, int(round(coverage_days or 1)))} day{'s' if round(coverage_days or 1) != 1 else ''}"
            plain_headline = f"This product may run out in {days_txt}."
            plain_explanation = (
                f"Only {available} units left (~{round(avg_daily, 1)} used/day)"
                + (f", with {incoming} already on the way." if incoming > 0 else f" and supplier delivery takes {lead_time} days.")
            )
            action_type = "create_order" if recommended_qty > 0 else "none"
            reason = (
                f"Consider ordering {recommended_qty} more units to avoid running out before your next delivery."
                if recommended_qty > 0
                else f"Incoming order of {incoming} units should cover upcoming demand."
            )
        elif rack_color == "yellow":
            plain_headline = (
                f"Consider ordering {recommended_qty} more units."
                if recommended_qty > 0
                else f"Stock for {product.name} is getting low."
            )
            plain_explanation = (
                f"You have {available} units left (~{int(round(coverage_days or 7))} days left). "
                + ("Demand for this product is increasing." if trend_dir == "increasing" else f"Supplier lead time is {lead_time} days.")
            )
            action_type = "create_order" if recommended_qty > 0 else "none"
            reason = (
                f"Ordering {recommended_qty} units keeps a {product.safety_stock}-unit safety cushion during the {lead_time}-day delivery window."
                if recommended_qty > 0
                else "Incoming stock is already scheduled to replenish this shelf."
            )
        elif rack_color == "blue":
            plain_headline = "You have more stock than you currently need."
            plain_explanation = f"{available} units on hand (~{int(round(coverage_days or 90))} days of supply), filling {round(rec.quantity_on_hand / max(1, rec.max_capacity) * 100)}% of this shelf."
            action_type = "pause_reorder"
            reason = "Pause new orders for this item and consider shifting stock or running a promotion."
        elif trend_dir == "increasing":
            plain_headline = "Demand for this product is increasing."
            plain_explanation = f"Stock is healthy today ({available} units, ~{int(round(coverage_days or 20))} days left), but recent demand is trending up."
            action_type = "create_order" if recommended_qty > 0 else "none"
            reason = (
                f"Consider ordering {recommended_qty} units ahead of rising demand."
                if recommended_qty > 0
                else "Current stock covers rising demand for now—keep an eye on weekly orders."
            )
        else:
            plain_headline = "Stock level is healthy."
            plain_explanation = f"{available} units available (~{int(round(coverage_days or 25))} days of supply)."
            action_type = "none"
            reason = "No action needed right now."

        results.append(
            {
                "inventory_record_id": rec.id,
                "product_id": product.id,
                "sku": product.sku,
                "product_name": product.name,
                "category": product.category,
                "warehouse_id": rec.warehouse_id,
                "warehouse_code": warehouse.code,
                "warehouse_name": warehouse.name,
                "aisle": rec.aisle,
                "rack": rec.rack,
                "level": rec.level,
                "bin": rec.bin,
                "quantity_on_hand": rec.quantity_on_hand,
                "quantity_reserved": rec.quantity_reserved,
                "current_available": available,
                "incoming_qty": incoming,
                "max_capacity": rec.max_capacity,
                "is_active": rec.is_active,
                "min_stock_threshold": product.min_stock_threshold,
                "safety_stock": product.safety_stock,
                "supplier_id": product.supplier_id,
                "supplier_name": product.supplier.name if product.supplier else "Default Supplier",
                "supplier_lead_time_days": lead_time,
                "avg_daily_forecast": round(avg_daily, 2),
                "forecast_7d_demand": round(f7, 1),
                "forecast_30d_demand": round(f30, 1),
                "coverage_days": coverage_days,
                "expected_stockout_date": stockout_date,
                "severity": severity,
                "rack_color": rack_color,
                "status_label": status_label,
                "calculation_basis": calculation_basis,
                "recommended_reorder_qty": recommended_qty,
                "recommendation_reason": reason,
                "plain_headline": plain_headline,
                "plain_explanation": plain_explanation,
                "action_type": action_type,
                "trend_direction": trend_dir,
            }
        )

    severity_rank = {"critical": 0, "high": 1, "medium": 2, "healthy": 3, "excess": 4, "inactive": 5}
    results.sort(key=lambda r: (severity_rank.get(r["severity"], 9), r["coverage_days"] if r["coverage_days"] is not None else 9999))
    return results
