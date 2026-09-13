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
