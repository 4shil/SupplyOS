from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    AnomalyAlert,
    ApprovalRequest,
    AuditLog,
    DemandHistory,
    ForecastModelRun,
    ForecastPoint,
    InventoryRecord,
    Order,
    Product,
    PurchaseOrderDraft,
    StockMovement,
    TrainingJob,
    Warehouse,
    WorkflowExecution,
)
from app.services.autopilot_service import get_autopilot_overview
from app.services.finance_service import get_financial_overview
from app.services.forecaster import create_training_job, run_training_job_background
from app.services.gpu_forecaster import get_compute_hardware_status, run_gpu_training_job_background
from app.services.risk_engine import evaluate_inventory_risks, get_latest_trained_runs
from app.services.supply_brain import predict_stockout_probabilities

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/overview")
def get_dashboard_overview(
    background_tasks: BackgroundTasks,
    warehouse_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    wh_query = db.query(Warehouse)
