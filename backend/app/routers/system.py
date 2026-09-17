import json
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    AnomalyAlert,
    AnomalyModelRun,
    ApprovalRequest,
    AuditLog,
    BudgetPeriod,
    DemandHistory,
    FinancialTransaction,
    ForecastModelRun,
    InventoryRecord,
    Order,
    Product,
    PurchaseOrderDraft,
    RiskModelRun,
    Shipment,
    StockMovement,
    StockTransferRequest,
    Supplier,
    TrainingJob,
    Warehouse,
    Workflow,
    WorkflowExecution,
)
from app.seed import clear_all_tables, seed_demo_database
from app.services.finance_service import get_active_budget, get_financial_overview
from app.services.forecaster import create_training_job, run_training_job_background, train_product_model
from app.services.gpu_forecaster import get_compute_hardware_status, run_gpu_training_job_background
from app.services.optimizer_engine import optimize_purchasing_plan
from app.services.supply_brain import predict_stockout_probabilities, run_anomaly_detection, train_lightgbm_risk_model
from app.services.workflow_engine import decide_approval_request, ensure_prebuilt_workflows, execute_workflow

router = APIRouter(prefix="/api/system", tags=["System & Onboarding"])


class WarehouseCreateSimple(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    city: str = Field(..., min_length=2, max_length=80)
    country: str = Field(default="India", max_length=80)
    capacity_units: int = Field(default=5000, gt=0)


class ScenarioInput(BaseModel):
    scenario: Literal[
        "demand_surge",
        "price_increase",
        "shipment_delay",
        "budget_reduction",
        "inventory_discrepancy",
    ]
    magnitude_pct: float = Field(default=45.0, ge=5.0, le=300.0)
    budget_override: Optional[float] = Field(default=None, gt=0)
    product_id: Optional[int] = None
