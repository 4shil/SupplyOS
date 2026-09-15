import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import AuditLog, AutopilotConfig, Workflow, WorkflowExecution, utcnow
from app.services.autopilot_service import get_or_create_autopilot_config, run_autopilot_cycle
from app.services.workflow_engine import execute_workflow

logger = logging.getLogger(__name__)


def _field_matches(expr: str, value: int) -> bool:
    if expr == "*":
        return True
    for part in expr.split(","):
        part = part.strip()
        if not part:
            continue
        if part.startswith("*/"):
            step = max(1, int(part[2:]))
            if value % step == 0:
                return True
        elif "-" in part:
            lo_s, hi_s = part.split("-", 1)
            if int(lo_s) <= value <= int(hi_s):
                return True
        else:
            if int(part) == value:
                return True
    return False
