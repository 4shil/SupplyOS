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
