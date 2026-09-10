import csv
import io
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AuditLog,
    BudgetPeriod,
    FinancialTransaction,
    InventoryRecord,
    Order,
    Product,
    PurchaseOrderDraft,
    utcnow,
)
from app.services.risk_engine import evaluate_inventory_risks
from app.services.security import acquire_write_lock, to_float_money, to_money


def get_active_budget(db: Session) -> Optional[BudgetPeriod]:
    budget = (
        db.query(BudgetPeriod)
        .filter(BudgetPeriod.is_active == True)
        .order_by(BudgetPeriod.id.desc())
        .first()
    )
    if not budget:
        today = date.today()
        start = today.replace(day=1)
        end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        budget = BudgetPeriod(
            name=f"{today.strftime('%B %Y')} Purchasing Budget",
            period_type="monthly",
            start_date=start,
            end_date=end,
            total_budget=250000.0,
            currency="INR",
            is_active=True,
        )
        db.add(budget)
        db.commit()
        db.refresh(budget)
    return budget


def set_budget(
    db: Session,
    *,
    name: str,
    total_budget: float,
    period_type: str = "monthly",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> BudgetPeriod:
    if total_budget <= 0:
        raise ValueError("Budget must be greater than zero")
    if total_budget > settings.max_budget_amount:
        raise ValueError(f"Budget cannot exceed INR {settings.max_budget_amount:,.2f}")
    today = date.today()
    s_date = start_date or today.replace(day=1)
    e_date = end_date or ((s_date + timedelta(days=32)).replace(day=1) - timedelta(days=1))

    acquire_write_lock(db)
    db.query(BudgetPeriod).filter(BudgetPeriod.is_active == True).update({"is_active": False})
    budget = BudgetPeriod(
        name=name.strip(),
        period_type=period_type,
        start_date=s_date,
        end_date=e_date,
        total_budget=to_float_money(total_budget),
        currency="INR",
        is_active=True,
    )
    db.add(budget)
    db.add(
        AuditLog(
            actor="user",
            action="budget_updated",
            entity_type="budget_period",
            summary=f"Set active purchasing budget '{budget.name}' to INR {budget.total_budget:,.2f}",
        )
    )
    db.commit()
    db.refresh(budget)
    try:
        from app.services.scheduler_service import dispatch_event_workflows
        dispatch_event_workflows(db, "budget_updated", event_tag=budget.name)
    except Exception:
        pass
    return budget


def get_available_budget_decimal(db: Session, warehouse_id: Optional[int] = None) -> Decimal:
    """Return exact Decimal remaining funds for the active budget period without triggering ML evaluation."""
    budget = get_active_budget(db)
    tx_q = db.query(FinancialTransaction).filter(
        FinancialTransaction.tx_date >= budget.start_date,
        FinancialTransaction.tx_date <= budget.end_date,
    )
    if warehouse_id is not None:
        tx_q = tx_q.filter(FinancialTransaction.warehouse_id == warehouse_id)
    period_txs = tx_q.all()
    spent = sum(
        (to_money(t.amount) for t in period_txs if t.tx_type in ("purchase_expense", "operating_expense") and t.status == "completed"),
        Decimal("0.00"),
    )
    committed = sum(
        (to_money(t.amount) for t in period_txs if t.tx_type == "committed_po" and t.status == "committed"),
        Decimal("0.00"),
    )
    return max(Decimal("0.00"), to_money(budget.total_budget) - spent - committed)


def get_financial_overview(db: Session, warehouse_id: Optional[int] = None) -> dict:
    budget = get_active_budget(db)
    s_date = budget.start_date
    e_date = budget.end_date

    tx_q = db.query(FinancialTransaction).filter(
        FinancialTransaction.tx_date >= s_date,
        FinancialTransaction.tx_date <= e_date,
    )
    if warehouse_id is not None:
        tx_q = tx_q.filter(FinancialTransaction.warehouse_id == warehouse_id)
    period_txs = tx_q.all()

    completed_purchases = sum(
        (to_money(t.amount) for t in period_txs if t.tx_type in ("purchase_expense", "operating_expense") and t.status == "completed"),
        Decimal("0.00"),
    )
    committed_purchases = sum(
        (to_money(t.amount) for t in period_txs if t.tx_type == "committed_po" and t.status == "committed"),
        Decimal("0.00"),
    )
    sales_revenue = sum(
        (to_money(t.amount) for t in period_txs if t.tx_type == "sales_revenue" and t.status == "completed"),
        Decimal("0.00"),
    )

    # Realized gross profit from completed sales revenue minus matched unit cost (fallback 65% COGS ratio if manual)
    total_cogs = Decimal("0.00")
    prod_map = {p.id: p for p in db.query(Product).all()}
    for t in period_txs:
        if t.tx_type == "sales_revenue" and t.status == "completed":
            amt_dec = to_money(t.amount)
            prod = prod_map.get(t.product_id) if t.product_id else None
            if prod and prod.selling_price > 0:
                total_cogs += amt_dec * (to_money(prod.unit_cost) / to_money(prod.selling_price))
            else:
                total_cogs += amt_dec * Decimal("0.65")
    gross_profit = to_float_money(sales_revenue - total_cogs)

    budget_total_dec = to_money(budget.total_budget)
    available_budget = to_float_money(max(Decimal("0.00"), budget_total_dec - completed_purchases - committed_purchases))

    # Inventory cost valuation & predictive financial metrics connected to SupplyBrain
    risks = evaluate_inventory_risks(db, warehouse_id=warehouse_id)
    inv_records = db.query(InventoryRecord).filter(InventoryRecord.product_id.isnot(None), InventoryRecord.is_active == True)
    if warehouse_id is not None:
        inv_records = inv_records.filter(InventoryRecord.warehouse_id == warehouse_id)
    inv_list = inv_records.all()

    inventory_valuation = Decimal("0.00")
    potential_retail_value = Decimal("0.00")
    for rec in inv_list:
        if rec.product and not rec.product.is_archived:
            qty_dec = Decimal(int(rec.quantity_on_hand))
            inventory_valuation += qty_dec * to_money(rec.product.unit_cost)
            potential_retail_value += qty_dec * to_money(rec.product.selling_price)

    # Expected 30-day purchasing expense, overstock capital exposure, and stockout revenue risk
    expected_30d_purchase_cost = Decimal("0.00")
    overstock_capital_exposure = Decimal("0.00")
    stockout_revenue_at_risk = Decimal("0.00")

    for r in risks:
        prod = prod_map.get(r["product_id"])
        if not prod or prod.is_archived:
            continue
        expected_30d_purchase_cost += Decimal(int(r["recommended_reorder_qty"])) * to_money(prod.unit_cost)
        if r["rack_color"] == "blue":
            excess_units = max(0, r["current_available"] - prod.min_stock_threshold * 2)
            overstock_capital_exposure += Decimal(excess_units) * to_money(prod.unit_cost)
        if r["rack_color"] in ("red", "yellow"):
            cov = r["coverage_days"] if r["coverage_days"] is not None else 0.0
            gap_days = max(0.0, r["supplier_lead_time_days"] - cov)
            lost_units = Decimal(str(round(gap_days * r["avg_daily_forecast"], 2)))
            margin = max(Decimal("0.00"), to_money(prod.selling_price) - to_money(prod.unit_cost))
            stockout_revenue_at_risk += lost_units * margin

    budget_shortfall = to_float_money(max(Decimal("0.00"), expected_30d_purchase_cost - to_money(available_budget)))

    # Safe budget exhaustion prediction bounded well inside datetime.date.max
    days_elapsed = max(1, (date.today() - s_date).days + 1)
    daily_spend_rate = float(completed_purchases + committed_purchases) / days_elapsed
    if daily_spend_rate > 1e-6 and available_budget > 0:
        raw_days = available_budget / daily_spend_rate
        max_safe_days = min(3650, max(1, (date.max - date.today()).days - 1))
        if raw_days > max_safe_days:
            days_until_exhaustion = float(max_safe_days)
            exhaustion_date = f">{max_safe_days}d"
        else:
            days_until_exhaustion = round(raw_days, 1)
            exhaustion_date = str(date.today() + timedelta(days=int(round(raw_days))))
    else:
        days_until_exhaustion = None
        exhaustion_date = None

    pending_drafts_count = db.query(PurchaseOrderDraft).filter(PurchaseOrderDraft.status == "pending_approval").count()
    pending_drafts_total = float(
        db.query(func.sum(PurchaseOrderDraft.total_cost))
        .filter(PurchaseOrderDraft.status == "pending_approval")
        .scalar()
        or 0.0
    )

    # Cashflow time-series by transaction date for interactive Finance charts
    by_day: dict[str, dict] = {}
    for t in sorted(period_txs, key=lambda x: x.tx_date):
        dkey = str(t.tx_date)
        row = by_day.setdefault(dkey, {"date": dkey, "actual_spend": 0.0, "committed": 0.0, "revenue": 0.0})
        amt = float(to_money(t.amount))
        if t.tx_type in ("purchase_expense", "operating_expense") and t.status == "completed":
            row["actual_spend"] = round(row["actual_spend"] + amt, 2)
        elif t.tx_type == "committed_po" and t.status == "committed":
            row["committed"] = round(row["committed"] + amt, 2)
        elif t.tx_type == "sales_revenue" and t.status == "completed":
            row["revenue"] = round(row["revenue"] + amt, 2)

    return {
        "currency": budget.currency,
        "cashflow_series": list(by_day.values()),
        "budget": {
            "id": budget.id,
            "name": budget.name,
            "period_type": budget.period_type,
            "start_date": str(s_date),
            "end_date": str(e_date),
            "total_budget": to_float_money(budget_total_dec),
            "completed_expenditure": to_float_money(completed_purchases),
            "committed_expenditure": to_float_money(committed_purchases),
            "available_budget": available_budget,
            "utilization_pct": round(float(completed_purchases + committed_purchases) / max(1.0, float(budget_total_dec)) * 100.0, 1),
        },
        "performance": {
            "sales_revenue": to_float_money(sales_revenue),
            "gross_profit": gross_profit,
            "inventory_valuation": to_float_money(inventory_valuation),
            "potential_retail_value": to_float_money(potential_retail_value),
        },
        "predictive": {
            "expected_30d_purchase_cost": to_float_money(expected_30d_purchase_cost),
            "budget_shortfall": budget_shortfall,
            "is_budget_insufficient": budget_shortfall > 0,
            "overstock_capital_exposure": to_float_money(overstock_capital_exposure),
            "stockout_margin_at_risk": to_float_money(stockout_revenue_at_risk),
            "days_until_budget_exhaustion": days_until_exhaustion,
            "predicted_exhaustion_date": exhaustion_date,
            "pending_drafts_count": pending_drafts_count,
            "pending_drafts_value": to_float_money(pending_drafts_total),
        },
    }


def record_transaction(
    db: Session,
    *,
    tx_type: str,
    amount: float,
    category: str,
    description: str,
    warehouse_id: Optional[int] = None,
    product_id: Optional[int] = None,
    order_id: Optional[int] = None,
    reference: str = "MANUAL",
    status: str = "completed",
    tx_date: Optional[date] = None,
) -> FinancialTransaction:
    if amount <= 0:
        raise ValueError("Transaction amount must be positive")
    tx = FinancialTransaction(
        tx_type=tx_type,
        status=status,
        amount=round(float(amount), 2),
        currency="INR",
        category=category,
        warehouse_id=warehouse_id,
        product_id=product_id,
        order_id=order_id,
        reference=reference,
        description=description,
        tx_date=tx_date or date.today(),
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return tx


def export_transactions_csv(db: Session) -> str:
    rows = db.query(FinancialTransaction).order_by(FinancialTransaction.tx_date.desc(), FinancialTransaction.id.desc()).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["date", "tx_type", "status", "amount", "currency", "category", "reference", "description"])
    for r in rows:
        w.writerow([str(r.tx_date), r.tx_type, r.status, r.amount, r.currency, r.category, r.reference, r.description])
    return buf.getvalue()


def import_transactions_csv(db: Session, csv_text: str) -> dict:
    reader = csv.DictReader(io.StringIO(csv_text))
    if not reader.fieldnames:
        raise ValueError("Empty CSV file")
    required = {"date", "tx_type", "amount"}
    missing = required - set(f.strip() for f in reader.fieldnames)
    if missing:
        raise ValueError(f"Missing CSV columns: {', '.join(sorted(missing))}")

    added = 0
    for row in reader:
        amt = float(row.get("amount") or 0)
        if amt <= 0:
            continue
        dt = date.fromisoformat((row.get("date") or "").strip())
        db.add(
            FinancialTransaction(
                tx_type=(row.get("tx_type") or "operating_expense").strip(),
                status=(row.get("status") or "completed").strip(),
                amount=round(amt, 2),
                currency=(row.get("currency") or "INR").strip(),
                category=(row.get("category") or "imported").strip(),
                reference=(row.get("reference") or "CSV-IMPORT").strip(),
                description=(row.get("description") or "").strip(),
                tx_date=dt,
            )
        )
        added += 1
    db.commit()
    return {"imported": added}


def get_profitability_report(db: Session) -> list[dict]:
    products = db.query(Product).filter(Product.is_archived == False).order_by(Product.sku.asc()).all()
    inv_map: dict[int, int] = {}
    for rec in db.query(InventoryRecord).filter(InventoryRecord.product_id.isnot(None), InventoryRecord.is_active == True).all():
        inv_map[rec.product_id] = inv_map.get(rec.product_id, 0) + rec.quantity_on_hand

    rows = []
    for p in products:
        qty = inv_map.get(p.id, 0)
        u_cost = to_money(p.unit_cost)
        u_sell = to_money(p.selling_price)
        margin = to_float_money(u_sell - u_cost)
        margin_pct = round((margin / max(0.01, float(u_sell))) * 100.0, 1)
        rows.append({
            "product_id": p.id,
            "sku": p.sku,
            "name": p.name,
            "category": p.category,
            "unit_cost": float(u_cost),
            "selling_price": float(u_sell),
            "unit_margin": margin,
            "margin_pct": margin_pct,
            "stock_units": qty,
            "stock_cost_value": to_float_money(Decimal(qty) * u_cost),
            "stock_retail_value": to_float_money(Decimal(qty) * u_sell),
        })
    rows.sort(key=lambda r: r["stock_cost_value"], reverse=True)
    return rows
