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
