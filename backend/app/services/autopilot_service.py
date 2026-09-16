import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models import (
    ApprovalRequest,
    AuditLog,
    AutopilotConfig,
    AutopilotDecision,
    ForecastModelRun,
    Product,
    PurchaseOrderDraft,
    RiskModelRun,
    StockTransferRequest,
    utcnow,
)
from app.services.finance_service import get_financial_overview
from app.services.optimizer_engine import optimize_purchasing_plan
from app.services.risk_engine import evaluate_inventory_risks, get_latest_trained_runs
from app.services.supply_brain import predict_stockout_probabilities, run_anomaly_detection


def get_or_create_autopilot_config(db: Session) -> AutopilotConfig:
    cfg = db.query(AutopilotConfig).order_by(AutopilotConfig.id.asc()).first()
    if not cfg:
        cfg = AutopilotConfig(
            enabled=True,
            objective="balanced",
            max_cycle_budget=75000.0,
            interval_minutes=15,
            auto_stage_po=True,
            auto_stage_transfers=True,
            require_approval=True,
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg
