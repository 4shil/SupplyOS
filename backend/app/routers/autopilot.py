from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AutopilotDecision
from app.services.autopilot_service import (
    get_autopilot_overview,
    run_autopilot_cycle,
    update_autopilot_config,
)

router = APIRouter(prefix="/api/autopilot", tags=["SupplyOS Autopilot"])


class AutopilotConfigIn(BaseModel):
    enabled: Optional[bool] = None
    objective: Optional[Literal["prevent_stockouts", "conserve_cash", "balanced"]] = None
    max_cycle_budget: Optional[float] = Field(default=None, gt=0, le=100_000_000.0)
    interval_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    auto_stage_po: Optional[bool] = None
    auto_stage_transfers: Optional[bool] = None
    require_approval: Optional[bool] = None


@router.get("")
def get_autopilot_status(db: Session = Depends(get_db)):
    return get_autopilot_overview(db)


@router.put("/config")
def save_autopilot_config(payload: AutopilotConfigIn, db: Session = Depends(get_db)):
    try:
        cfg = update_autopilot_config(db, **payload.model_dump(exclude_unset=True))
        return {
            "id": cfg.id,
            "enabled": cfg.enabled,
            "objective": cfg.objective,
            "max_cycle_budget": float(cfg.max_cycle_budget),
            "interval_minutes": cfg.interval_minutes,
            "auto_stage_po": cfg.auto_stage_po,
            "auto_stage_transfers": cfg.auto_stage_transfers,
            "require_approval": cfg.require_approval,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/run")
def trigger_autopilot_run(db: Session = Depends(get_db)):
    return run_autopilot_cycle(db, trigger_source="manual")


@router.post("/decisions/{decision_id}/dismiss")
def dismiss_autopilot_decision(decision_id: int, db: Session = Depends(get_db)):
    dec = db.query(AutopilotDecision).filter(AutopilotDecision.id == decision_id).first()
    if not dec:
        raise HTTPException(status_code=404, detail="Autopilot decision not found")
    dec.status = "dismissed"
    db.commit()
    return {"id": dec.id, "status": dec.status}
