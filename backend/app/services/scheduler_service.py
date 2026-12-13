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


def cron_matches(cron_expr: Optional[str], dt: datetime) -> bool:
    """Evaluate standard 5-field cron expression (`min hour dom month dow`)."""
    if not cron_expr:
        return False
    fields = cron_expr.strip().split()
    if len(fields) != 5:
        return False
    m_s, h_s, dom_s, mon_s, dow_s = fields
    # Python weekday(): Mon=0..Sun=6 -> convert to cron Sun=0/7, Mon=1..Sat=6
    cron_dow = (dt.weekday() + 1) % 7
    try:
        return (
            _field_matches(m_s, dt.minute)
            and _field_matches(h_s, dt.hour)
            and _field_matches(dom_s, dt.day)
            and _field_matches(mon_s, dt.month)
            and (_field_matches(dow_s, cron_dow) or (cron_dow == 0 and _field_matches(dow_s, 7)))
        )
    except ValueError:
        return False


def recover_interrupted_executions(db: Session) -> int:
    """Safely mark any stale `running` workflow executions interrupted by crash/restart."""
    cutoff = utcnow() - timedelta(minutes=3)
    stale = (
        db.query(WorkflowExecution)
        .filter(WorkflowExecution.status == "running", WorkflowExecution.started_at < cutoff)
        .all()
    )
    for ex in stale:
        ex.status = "failed"
        ex.error_message = "Recovered after unexpected application restart"
        ex.summary = "Interrupted by restart; safe to re-run."
        ex.finished_at = utcnow()
    if stale:
        db.commit()
    return len(stale)


def run_scheduler_tick(db: Session, *, now: Optional[datetime] = None) -> dict:
    """Execute scheduled cron workflows & periodic Autopilot cycles with minute-level deduplication."""
    cur = now or datetime.now(timezone.utc)
    slot = cur.strftime("%Y%m%d%H%M")
    triggered_workflows: list[int] = []

    scheduled_wfs = (
        db.query(Workflow)
        .filter(Workflow.is_active == True, Workflow.schedule_cron.isnot(None))
        .all()
    )
    for wf in scheduled_wfs:
        if cron_matches(wf.schedule_cron, cur):
            idem = f"cron:{wf.id}:{slot}"
            existing = db.query(WorkflowExecution).filter(WorkflowExecution.idempotency_key == idem).first()
            if existing is None:
                execute_workflow(db, wf.id, trigger_source="scheduler", idempotency_key=idem)
                triggered_workflows.append(wf.id)

    autopilot_ran = False
    cfg: AutopilotConfig = get_or_create_autopilot_config(db)
    if cfg.enabled:
        last_at = cfg.last_run_at
        if last_at is not None and last_at.tzinfo is None:
            last_at = last_at.replace(tzinfo=timezone.utc)
        due = last_at is None or (cur - last_at).total_seconds() >= (cfg.interval_minutes * 60)
        if due:
            run_autopilot_cycle(db, trigger_source="scheduler")
            autopilot_ran = True

    return {"triggered_workflows": triggered_workflows, "autopilot_ran": autopilot_ran}


def dispatch_event_workflows(db: Session, trigger_type: str, event_tag: str = "") -> list[int]:
    """Run active event-driven workflows matching `trigger_type` (`stock_changed`, `new_order`, `budget_updated`)."""
    now = datetime.now(timezone.utc)
    slot = now.strftime("%Y%m%d%H%M")
    matching = (
        db.query(Workflow)
        .filter(Workflow.is_active == True, Workflow.trigger_type == trigger_type)
        .all()
    )
    executed_ids: list[int] = []
    for wf in matching:
        idem = f"evt:{trigger_type}:{wf.id}:{slot}"
        existing = db.query(WorkflowExecution).filter(WorkflowExecution.idempotency_key == idem).first()
        if existing is None:
            ex = execute_workflow(db, wf.id, trigger_source=f"event:{trigger_type}", idempotency_key=idem)
            executed_ids.append(ex.id)
    if executed_ids:
        db.add(
            AuditLog(
                actor="supplyflow",
                action="event_triggered",
                entity_type="workflow",
                summary=f"Event `{trigger_type}` ({event_tag}) triggered {len(executed_ids)} workflow execution(s).",
            )
        )
        db.commit()
    return executed_ids


async def scheduler_background_loop(stop_event: asyncio.Event) -> None:
    """Lightweight asyncio scheduler loop executed cleanly inside FastAPI lifespan."""
    # Short startup delay avoids running scheduled cycles during ephemeral test fixtures
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=4.0)
        return
    except asyncio.TimeoutError:
        pass

    while not stop_event.is_set():
        db = SessionLocal()
        try:
            run_scheduler_tick(db)
        except Exception as exc:
            logger.warning("Scheduler tick error: %s", exc)
        finally:
            db.close()

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=30.0)
        except asyncio.TimeoutError:
            continue
