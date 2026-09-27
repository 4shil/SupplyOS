import json
from datetime import datetime, timedelta, timezone

from app.models import (
    ApprovalRequest,
    AutopilotConfig,
    AutopilotDecision,
    Order,
    PurchaseOrderDraft,
    Workflow,
    WorkflowExecution,
    WorkflowNodeLog,
    utcnow,
)
from app.services.autopilot_service import run_autopilot_cycle, update_autopilot_config
from app.services.scheduler_service import (
    cron_matches,
    dispatch_event_workflows,
    recover_interrupted_executions,
    run_scheduler_tick,
)
from app.services.workflow_engine import (
    cancel_workflow_execution,
    decide_approval_request,
    execute_workflow,
    pause_workflow_execution,
    resume_paused_execution,
)


def test_cron_matching_and_duplicate_slot_prevention(test_db):
    db, _ = test_db
    # Sunday 2026-12-13 at 08:00 UTC (Python weekday() == 6 -> cron dow 0 or 7)
    dt_match = datetime(2026, 12, 13, 8, 0, tzinfo=timezone.utc)
    dt_miss = datetime(2026, 12, 13, 9, 15, tzinfo=timezone.utc)

    assert cron_matches("0 8 * * *", dt_match) is True
    assert cron_matches("0 8 * * 0", dt_match) is True
    assert cron_matches("0 */4 * * *", dt_match) is True
    assert cron_matches("0 8 * * *", dt_miss) is False
    assert cron_matches("invalid-cron", dt_match) is False

    wf = Workflow(
        slug="cron-test-flow",
        name="Cron Test Flow",
        description="Scheduled check",
        is_active=True,
        trigger_type="schedule",
        schedule_cron="0 8 * * *",
        nodes_json=json.dumps([
            {"id": "n1", "type": "trigger_schedule", "label": "8 AM Cron", "position": {"x": 50, "y": 50}, "config": {}},
            {"id": "n2", "type": "action_generate_report", "label": "Report", "position": {"x": 250, "y": 50}, "config": {}},
        ]),
        edges_json=json.dumps([{"id": "e1", "source": "n1", "target": "n2"}]),
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)

    # First scheduler tick executes cron workflow once
    first = run_scheduler_tick(db, now=dt_match)
    assert wf.id in first["triggered_workflows"]

    # Second tick in same minute slot must NOT duplicate execution
    second = run_scheduler_tick(db, now=dt_match)
    assert wf.id not in second["triggered_workflows"]


def test_startup_recovery_marks_stale_running_failed(test_db):
    db, _ = test_db
    wf = db.query(Workflow).first()
    stale = WorkflowExecution(
        workflow_id=wf.id,
        trigger_source="manual",
        status="running",
        summary="In flight",
        started_at=utcnow() - timedelta(minutes=10),
    )
    fresh = WorkflowExecution(
        workflow_id=wf.id,
        trigger_source="manual",
        status="completed",
        summary="Done",
        started_at=utcnow() - timedelta(minutes=1),
    )
    db.add_all([stale, fresh])
    db.commit()

    recovered = recover_interrupted_executions(db)
    db.refresh(stale)
    db.refresh(fresh)

    assert recovered == 1
    assert stale.status == "failed"
    assert fresh.status == "completed"
