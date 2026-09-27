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
