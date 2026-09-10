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
