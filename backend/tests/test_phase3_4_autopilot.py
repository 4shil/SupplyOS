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


def test_approval_resumes_workflow_downstream_nodes(client, test_db):
    db, _ = test_db
    wf = Workflow(
        slug="resume-after-approval",
        name="Resume After Approval",
        description="Tests downstream execution post-approval",
        is_active=True,
        trigger_type="manual",
        nodes_json=json.dumps([
            {"id": "n1", "type": "trigger_manual", "label": "Start", "position": {"x": 40, "y": 80}, "config": {}},
            {"id": "n2", "type": "opt_optimize_budget", "label": "Optimize Budget", "position": {"x": 200, "y": 80}, "config": {"budget_limit": 45000}},
            {"id": "n3", "type": "action_create_po_draft", "label": "Stage PO Drafts", "position": {"x": 360, "y": 80}, "config": {}},
            {"id": "n4", "type": "approval_purchase", "label": "Manager Approval", "position": {"x": 520, "y": 80}, "config": {}},
            {"id": "n5", "type": "action_notify_manager", "label": "Post-Approval Notify", "position": {"x": 700, "y": 80}, "config": {}},
        ]),
        edges_json=json.dumps([
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
            {"id": "e3", "source": "n3", "target": "n4"},
            {"id": "e4", "source": "n4", "target": "n5"},
        ]),
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)

    ex = execute_workflow(db, wf.id, trigger_source="manual")
    assert ex.status == "waiting_approval"

    logs_before = db.query(WorkflowNodeLog).filter(WorkflowNodeLog.execution_id == ex.id).all()
    assert "n5" not in {l.node_id for l in logs_before}

    app_req = db.query(ApprovalRequest).filter(ApprovalRequest.workflow_execution_id == ex.id).first()
    assert app_req is not None and app_req.status == "pending"

    res = client.post(f"/api/workflows/approvals/{app_req.id}/decide", json={"approve": True})
    assert res.status_code == 200
    assert res.json()["status"] == "approved"

    db.refresh(ex)
    logs_after = db.query(WorkflowNodeLog).filter(WorkflowNodeLog.execution_id == ex.id).all()
    assert ex.status == "completed"
    assert "n5" in {l.node_id for l in logs_after}


def test_pause_resume_and_cancel_closes_pending_drafts(test_db):
    db, _ = test_db
    wf = db.query(Workflow).filter(Workflow.slug == "intelligent-replenishment").first()
    assert wf is not None

    ex = execute_workflow(db, wf.id, trigger_source="manual")
    assert ex.status in ("waiting_approval", "completed")
    if ex.status == "waiting_approval":
        paused = pause_workflow_execution(db, ex.id)
        assert paused.status == "paused"

        resumed = resume_paused_execution(db, ex.id)
        assert resumed.status == "waiting_approval"

        cancelled = cancel_workflow_execution(db, ex.id)
        assert cancelled.status == "cancelled"

        still_pending_app = (
            db.query(ApprovalRequest)
            .filter(ApprovalRequest.workflow_execution_id == ex.id, ApprovalRequest.status == "pending")
            .count()
        )
        still_pending_draft = (
            db.query(PurchaseOrderDraft)
            .filter(PurchaseOrderDraft.workflow_execution_id == ex.id, PurchaseOrderDraft.status == "pending_approval")
            .count()
        )
        assert still_pending_app == 0
        assert still_pending_draft == 0


def test_event_driven_workflow_dispatch(test_db):
    db, _ = test_db
    before_count = db.query(WorkflowExecution).count()
    triggered = dispatch_event_workflows(db, "stock_changed", event_tag="unit-test")
    after_count = db.query(WorkflowExecution).count()
    assert len(triggered) >= 1
    assert after_count > before_count


def test_autopilot_config_cycle_and_approval_safety(client, test_db):
    db, _ = test_db
    orders_before = db.query(Order).count()

    cfg_res = client.put(
        "/api/autopilot/config",
        json={"enabled": True, "objective": "prevent_stockouts", "max_cycle_budget": 40000, "interval_minutes": 30},
    )
    assert cfg_res.status_code == 200
    assert cfg_res.json()["objective"] == "prevent_stockouts"

    run_res = client.post("/api/autopilot/run")
    assert run_res.status_code == 200
    payload = run_res.json()
    assert "model_provenance" in payload
    assert 0 <= payload["confidence_pct"] <= 100
    assert payload["decisions_created"] >= 1

    # Autopilot must NEVER create real Orders without explicit manager approval
    orders_after = db.query(Order).count()
    assert orders_after == orders_before

    ov = client.get("/api/autopilot")
    assert ov.status_code == 200
    assert len(ov.json()["decisions"]) >= 1
    first_dec = ov.json()["decisions"][0]
    assert first_dec["expected_consequence"]
    assert first_dec["model_provenance"]
