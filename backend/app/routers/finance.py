from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import FinancialTransaction, PurchaseOrderDraft
from app.services.finance_service import (
    export_transactions_csv,
    get_financial_overview,
    get_profitability_report,
    import_transactions_csv,
    record_transaction,
    set_budget,
)

router = APIRouter(prefix="/api/finance", tags=["SupplyFinance"])


class BudgetInput(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    total_budget: float = Field(..., gt=0, le=100_000_000.0)
    period_type: Literal["monthly", "custom"] = "monthly"
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class TransactionInput(BaseModel):
    tx_type: Literal["purchase_expense", "sales_revenue", "operating_expense", "committed_po"]
    amount: float = Field(..., gt=0, le=100_000_000.0)
    category: str = Field(default="operations", max_length=48)
    description: str = Field(default="", max_length=300)
    warehouse_id: Optional[int] = None
    product_id: Optional[int] = None
    reference: str = Field(default="MANUAL", max_length=80)
    tx_date: Optional[date] = None


@router.get("/overview")
def finance_overview(warehouse_id: Optional[int] = Query(default=None), db: Session = Depends(get_db)):
    return get_financial_overview(db, warehouse_id=warehouse_id)


@router.post("/budget")
def update_active_budget(payload: BudgetInput, db: Session = Depends(get_db)):
    try:
        b = set_budget(
            db,
            name=payload.name,
            total_budget=payload.total_budget,
            period_type=payload.period_type,
            start_date=payload.start_date,
            end_date=payload.end_date,
        )
        return {"id": b.id, "name": b.name, "total_budget": b.total_budget, "currency": b.currency}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/transactions")
def list_transactions(
    tx_type: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(FinancialTransaction).order_by(FinancialTransaction.tx_date.desc(), FinancialTransaction.id.desc())
    if tx_type and tx_type != "all":
        q = q.filter(FinancialTransaction.tx_type == tx_type)
    return [
        {
            "id": t.id,
            "tx_type": t.tx_type,
            "status": t.status,
            "amount": t.amount,
            "currency": t.currency,
            "category": t.category,
            "reference": t.reference,
            "description": t.description,
            "tx_date": str(t.tx_date),
        }
        for t in q.limit(limit).all()
    ]


@router.post("/transactions", status_code=201)
def create_transaction(payload: TransactionInput, db: Session = Depends(get_db)):
    try:
        t = record_transaction(
            db,
            tx_type=payload.tx_type,
            amount=payload.amount,
            category=payload.category,
            description=payload.description,
            warehouse_id=payload.warehouse_id,
            product_id=payload.product_id,
            reference=payload.reference,
            tx_date=payload.tx_date,
        )
        return {"id": t.id, "amount": t.amount, "tx_type": t.tx_type}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/profitability")
def product_profitability(db: Session = Depends(get_db)):
    return get_profitability_report(db)


@router.get("/po-drafts")
def list_po_drafts(status: Optional[str] = Query(default=None), db: Session = Depends(get_db)):
    q = db.query(PurchaseOrderDraft).order_by(PurchaseOrderDraft.created_at.desc())
    if status and status != "all":
        q = q.filter(PurchaseOrderDraft.status == status)
    return [
        {
            "id": d.id,
            "draft_number": d.draft_number,
            "warehouse_id": d.warehouse_id,
            "warehouse_name": d.warehouse.name if d.warehouse else "",
            "product_id": d.product_id,
            "sku": d.product.sku if d.product else "",
            "product_name": d.product.name if d.product else "",
            "supplier_id": d.supplier_id,
            "supplier_name": d.supplier.name if d.supplier else "Default Supplier",
            "quantity": d.quantity,
            "unit_cost": d.unit_cost,
            "total_cost": d.total_cost,
            "status": d.status,
            "source": d.source,
            "reason": d.reason,
            "approved_order_id": d.approved_order_id,
            "created_at": d.created_at,
        }
        for d in q.all()
    ]


@router.get("/export.csv")
def export_finance_csv(db: Session = Depends(get_db)):
    return Response(
        content=export_transactions_csv(db),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=supplyos_finance_ledger.csv"},
    )


@router.post("/import.csv")
async def import_finance_csv(file: UploadFile = File(...), db: Session = Depends(get_db)):
    raw = await file.read()
    try:
        return import_transactions_csv(db, raw.decode("utf-8-sig"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
