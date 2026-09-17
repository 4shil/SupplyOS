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
