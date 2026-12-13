from app.models import ApprovalRequest, FinancialTransaction, Order, PurchaseOrderDraft, Workflow, WorkflowExecution
from app.services.finance_service import get_financial_overview, set_budget
from app.services.optimizer_engine import optimize_purchasing_plan, run_strategy_backtest
from app.services.supply_brain import extract_stockout_risk_features, run_anomaly_detection, train_lightgbm_risk_model
from app.services.workflow_engine import decide_approval_request, execute_workflow, validate_workflow_graph


def test_supply_finance_and_milp_optimizer(test_db):
    db, _ = test_db
    set_budget(db, name="Tight Test Budget", total_budget=60000.0)
    fin = get_financial_overview(db)
    assert fin["budget"]["total_budget"] == 60000.0
    assert fin["performance"]["inventory_valuation"] > 0

    plan = optimize_purchasing_plan(db, budget_limit=25000.0)
    assert plan["total_recommended_cost"] <= 25000.0 + 1e-2
    assert plan["comparison_vs_fixed_threshold"]["milp_budget_compliant"] is True
    assert len(plan["recommended_items"]) > 0


def test_lightgbm_and_isolation_forest(test_db):
    db, _ = test_db
    risk_run = train_lightgbm_risk_model(db)
    assert risk_run.status == "trained"
    assert risk_run.f1 is not None and risk_run.f1 >= 0.4
    assert risk_run.pr_auc is not None and risk_run.pr_auc >= 0.4
    assert "provenance" in (risk_run.warning_message or "").lower()

    # Shared feature extraction produces deterministic identical vector
    import numpy as np
    f1 = extract_stockout_risk_features(
        available_qty=20, incoming_qty=10, sales_velocity_7d=5.0,
        forecast_velocity_7d=5.5, lead_time_days=6, dow=2,
        historical_demand_arr=np.array([4, 5, 6, 4, 15, 5, 5, 4, 6]),
    )
    assert f1["historical_spike_rate"] > 0

    anom = run_anomaly_detection(db)
    assert anom["samples_evaluated"] >= 45
    assert "synthetic_calibration" in anom
    assert anom["synthetic_calibration"]["precision"] >= 0.7
    assert anom["anomalies_flagged"] >= 1


def test_three_strategy_backtest_fair_comparison(client, test_db):
    res = client.get("/api/ml/strategy-comparison?days=60&cycle_budget=55000")
    assert res.status_code == 200
    body = res.json()
    assert len(body["strategies"]) == 3
    for s in body["strategies"]:
        assert 0.0 <= s["inventory_availability_pct"] <= 100.0
        assert s["total_purchasing_spend"] <= 55000.0 * 5 + 1.0  # 5 cycles over 60d (t=0,14,28,42,56)


def test_workflow_validation_and_approval_execution(test_db):
    db, _ = test_db
    # Cycle detection
    errs = validate_workflow_graph(
        [{"id": "a", "type": "trigger_manual"}, {"id": "b", "type": "intel_stockout_risk"}],
        [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}],
    )
    assert any("cycle" in e.lower() for e in errs)

    # Execute Intelligent Replenishment -> pauses at Manager Approval
    wf = db.query(Workflow).filter_by(slug="intelligent-replenishment").first()
    ex = execute_workflow(db, wf.id, trigger_source="pytest")
    assert ex.status in ("waiting_approval", "completed")
    if ex.status == "waiting_approval":
        req = db.query(ApprovalRequest).filter_by(workflow_execution_id=ex.id, status="pending").first()
        assert req is not None
        orders_before = db.query(Order).count()
        decide_approval_request(db, req.id, approve=True)
        db.refresh(ex)
        assert ex.status == "completed"
        assert db.query(Order).count() > orders_before


def test_mandatory_11_step_e2e_scenario_and_copilot_tools(client):
    orders_before = len(client.get("/api/orders").json())
    # Steps 1-8 via isolated E2E sandbox endpoint
    res = client.post("/api/system/demo/e2e-scenario")
    assert res.status_code == 200
    body = res.json()
    assert body["isolated_sandbox"] is True
    assert body["steps_completed"] == 8
    assert body["awaiting_manager_approval"] is True
    approval_id = body["approval_request_id"]

    # Operational orders table must remain untouched by demo scenario
    assert len(client.get("/api/orders").json()) == orders_before

    # Step 9-11: Manager approves plan inside sandbox -> updates sandbox Orders, Finance, and Workflow History
    dec = client.post(f"/api/system/demo/e2e-scenario/approve?approval_id={approval_id}")
    assert dec.status_code == 200
    assert dec.json()["steps_completed"] == 11
    assert dec.json()["approval_status"] == "approved"
    assert dec.json()["orders_created"] >= 1
    assert len(client.get("/api/orders").json()) == orders_before

    # Verify Copilot controlled tools
    opt_cp = client.post("/api/copilot/query", json={"question": "Optimize purchases using a budget of ₹50,000"})
    assert opt_cp.status_code == 200
    assert "MILP Purchase Optimization" in opt_cp.json()["answer"]
    assert opt_cp.json()["proposed_action"] is not None

    wf_cp = client.post("/api/copilot/query", json={"question": "Create an automation that checks shortages every morning"})
    assert wf_cp.status_code == 200
    assert wf_cp.json()["proposed_action"]["type"] == "save_workflow_draft"
