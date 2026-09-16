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


def update_autopilot_config(
    db: Session,
    *,
    enabled: Optional[bool] = None,
    objective: Optional[str] = None,
    max_cycle_budget: Optional[float] = None,
    interval_minutes: Optional[int] = None,
    auto_stage_po: Optional[bool] = None,
    auto_stage_transfers: Optional[bool] = None,
    require_approval: Optional[bool] = None,
) -> AutopilotConfig:
    cfg = get_or_create_autopilot_config(db)
    if enabled is not None:
        cfg.enabled = enabled
    if objective in ("prevent_stockouts", "conserve_cash", "balanced"):
        cfg.objective = objective
    if max_cycle_budget is not None:
        if max_cycle_budget <= 0 or max_cycle_budget > 100_000_000:
            raise ValueError("Autopilot max_cycle_budget must be between 1 and 100,000,000")
        cfg.max_cycle_budget = round(float(max_cycle_budget), 2)
    if interval_minutes is not None:
        cfg.interval_minutes = max(1, min(1440, int(interval_minutes)))
    if auto_stage_po is not None:
        cfg.auto_stage_po = auto_stage_po
    if auto_stage_transfers is not None:
        cfg.auto_stage_transfers = auto_stage_transfers
    if require_approval is not None:
        cfg.require_approval = require_approval

    cfg.updated_at = utcnow()
    db.add(
        AuditLog(
            actor="user",
            action="autopilot_configured",
            entity_type="autopilot_config",
            entity_id=str(cfg.id),
            summary=f"Autopilot updated: {'ON' if cfg.enabled else 'OFF'} · objective={cfg.objective} · cap ₹{float(cfg.max_cycle_budget):,.0f}",
        )
    )
    db.commit()
    db.refresh(cfg)
    return cfg


def _compute_provenance_and_confidence(db: Session, risks: list[dict]) -> tuple[str, float, bool]:
    """Compute honest model provenance string, fallback status, and coverage-based confidence."""
    latest_forecasts = get_latest_trained_runs(db)
    trained_fc = sum(1 for r in latest_forecasts.values() if r.status == "trained")
    total_prods = max(1, db.query(Product).filter(Product.is_archived == False).count())
    risk_run = db.query(RiskModelRun).order_by(RiskModelRun.id.desc()).first()
    lgb_ok = bool(risk_run and risk_run.status == "trained")

    parts = []
    if trained_fc > 0:
        parts.append(f"Prophet ({trained_fc}/{total_prods} SKUs)")
    else:
        parts.append("Historical Moving Avg Fallback")

    if lgb_ok:
        parts.append(f"LightGBM (F1={risk_run.f1})")
    else:
        parts.append("Coverage Heuristic Fallback")

    parts.append("Isolation Forest")
    parts.append("SciPy HiGHS MILP")

    fallback_active = (trained_fc == 0) or (not lgb_ok)
    fc_ratio = trained_fc / total_prods
    lgb_score = float(risk_run.pr_auc or 0.65) if lgb_ok else 0.55
    conf_pct = round(min(96.0, max(42.0, (0.55 * fc_ratio + 0.45 * lgb_score) * 100.0)), 1)
    return " + ".join(parts), conf_pct, fallback_active


def run_autopilot_cycle(db: Session, *, trigger_source: str = "manual") -> dict:
    """
    Continuous/periodic SupplyOS Autopilot monitoring pass.
    Observes Prophet forecasts, LightGBM risk, Isolation Forest anomalies, SupplyFinance budget,
    and same-SKU transfer pairs; stages explainable decisions & approval checkpoints without unauthorized spend.
    """
    cfg = get_or_create_autopilot_config(db)
    fin = get_financial_overview(db)
    raw_risks = evaluate_inventory_risks(db)
    risks = predict_stockout_probabilities(db, raw_risks)
    provenance_str, conf_pct, fallback_active = _compute_provenance_and_confidence(db, risks)

    # Clear previous unapproved 'prepared' decisions cleanly only if not linked to pending user approval
    # Avoid duplicating pending decisions if pending approvals already cover an identical replenishment cycle
    existing_pending_po = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.approval_type == "purchase_order", ApprovalRequest.status == "pending")
        .first()
    )

    decisions_created: list[AutopilotDecision] = []
