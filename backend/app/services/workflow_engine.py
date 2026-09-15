import json
import time
import uuid
from collections import deque
from datetime import date, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.models import (
    ApprovalRequest,
    AuditLog,
    InventoryRecord,
    Order,
    OrderItem,
    Product,
    PurchaseOrderDraft,
    Shipment,
    StockMovement,
    StockTransferRequest,
    Workflow,
    WorkflowExecution,
    WorkflowNodeLog,
    utcnow,
)
from app.schemas import OrderCreate, OrderItemInput
from app.services.finance_service import get_financial_overview
from app.services.optimizer_engine import optimize_purchasing_plan
from app.services.order_service import create_order_with_shipment
from app.services.supply_brain import predict_stockout_probabilities, run_anomaly_detection

NODE_CATALOG = [
    # Triggers
    {"type": "trigger_manual", "category": "triggers", "label": "Manual Execution", "description": "Start workflow on demand or via Copilot."},
    {"type": "trigger_schedule", "category": "triggers", "label": "Scheduled Check", "description": "Run automatically on a daily/hourly schedule."},
    {"type": "trigger_customer_order", "category": "triggers", "label": "New Customer Order", "description": "Fires when an outbound order arrives."},
    {"type": "trigger_stock_changed", "category": "triggers", "label": "Stock Level Changed", "description": "Fires after inventory additions or removals."},
    {"type": "trigger_new_shipment", "category": "triggers", "label": "New Shipment", "description": "Fires when a supplier shipment is logged."},
    {"type": "trigger_budget_updated", "category": "triggers", "label": "Budget Updated", "description": "Fires when monthly purchasing budget changes."},
    # Intelligence
    {"type": "intel_predict_demand", "category": "intelligence", "label": "Predict Product Demand", "description": "Load cached Prophet/ML 7d and 30d demand forecasts."},
    {"type": "intel_stockout_risk", "category": "intelligence", "label": "Calculate Stockout Risk", "description": "Run LightGBM + forecast coverage stockout probabilities."},
    {"type": "intel_detect_anomalies", "category": "intelligence", "label": "Detect Anomalies", "description": "Scan stock movements, demand spikes, and costs with Isolation Forest."},
    {"type": "intel_predict_purchasing", "category": "intelligence", "label": "Predict Purchasing Needs", "description": "Estimate 30-day purchasing cost vs available budget."},
    {"type": "intel_recommendations", "category": "intelligence", "label": "Generate Recommendations", "description": "Synthesize plain-language operational recommendations."},
    # Logic
    {"type": "logic_if_else", "category": "logic", "label": "If / Else Condition", "description": "Branch workflow based on shortages, shortfall, or anomalies."},
    {"type": "logic_compare_values", "category": "logic", "label": "Compare Values", "description": "Compare a metric against a configured threshold."},
    {"type": "logic_filter_products", "category": "logic", "label": "Filter Products", "description": "Filter SKUs by risk severity or overstock status."},
    {"type": "logic_check_budget", "category": "logic", "label": "Check Available Budget", "description": "Check whether available funds cover unconstrained replenishment."},
    {"type": "logic_evaluate_severity", "category": "logic", "label": "Evaluate Risk Severity", "description": "Classify findings into critical, high, medium, or low priority."},
    # Optimization
    {"type": "opt_optimize_budget", "category": "optimization", "label": "Optimize Purchasing Budget", "description": "Solve SciPy MILP to fit highest-impact purchases inside budget."},
    {"type": "opt_calculate_replenishment", "category": "optimization", "label": "Calculate Replenishment Qty", "description": "Compute lead-time + safety-stock reorder quantities."},
    {"type": "opt_prioritize_critical", "category": "optimization", "label": "Prioritize Critical Inventory", "description": "Rank SKUs by LightGBM stockout probability and margin."},
    {"type": "opt_recommend_transfers", "category": "optimization", "label": "Recommend Stock Transfers", "description": "Identify overstocked shelves that can supply low-stock sites."},
    # Actions
    {"type": "action_create_po_draft", "category": "actions", "label": "Create Purchase Order Draft", "description": "Stage optimized PO drafts (requires manager approval before spend)."},
    {"type": "action_generate_report", "category": "actions", "label": "Generate Inventory Report", "description": "Write an executive summary briefing into the audit timeline."},
    {"type": "action_create_transfer_request", "category": "actions", "label": "Create Stock Transfer Request", "description": "Stage an inter-warehouse transfer request for approval."},
    {"type": "action_notify_manager", "category": "actions", "label": "Notify Warehouse Manager", "description": "Post a high-priority operational alert to Overview."},
    {"type": "action_budget_recommendation", "category": "actions", "label": "Budget Adjustment Suggestion", "description": "Prepare a budget top-up or reallocation proposal."},
    # Human Approval
    {"type": "approval_purchase", "category": "approval", "label": "Request Purchase Approval", "description": "Pause workflow until manager approves staged PO drafts."},
    {"type": "approval_transfer", "category": "approval", "label": "Confirm Stock Transfer", "description": "Pause workflow until manager confirms warehouse stock transfer."},
    {"type": "approval_budget", "category": "approval", "label": "Approve Budget Allocation", "description": "Pause workflow until manager approves budget adjustment."},
]

VALID_NODE_TYPES = {n["type"]: n for n in NODE_CATALOG}


def _template_definitions() -> list[dict]:
    return [
        {
            "slug": "intelligent-replenishment",
            "name": "Intelligent Replenishment",
            "template_key": "intelligent_replenishment",
            "trigger_type": "manual",
            "schedule_cron": "0 7 * * *",
            "description": "Predict demand, detect stockout risks, optimize purchasing within budget via MILP, and prepare PO drafts for manager approval.",
            "nodes": [
                {"id": "n1", "type": "trigger_manual", "label": "Daily / Manual Trigger", "position": {"x": 40, "y": 40}, "config": {}},
                {"id": "n2", "type": "intel_predict_demand", "label": "Predict Product Demand", "position": {"x": 325, "y": 40}, "config": {}},
                {"id": "n3", "type": "intel_stockout_risk", "label": "LightGBM Risk Scoring", "position": {"x": 610, "y": 40}, "config": {"min_prob": 35}},
                {"id": "n4", "type": "logic_check_budget", "label": "Check Available Budget", "position": {"x": 895, "y": 40}, "config": {}},
                {"id": "n5", "type": "opt_optimize_budget", "label": "SciPy Budget Optimizer", "position": {"x": 40, "y": 225}, "config": {}},
                {"id": "n6", "type": "action_create_po_draft", "label": "Draft Purchase Orders", "position": {"x": 325, "y": 225}, "config": {"max_drafts": 6}},
                {"id": "n7", "type": "approval_purchase", "label": "Manager Purchase Approval", "position": {"x": 610, "y": 225}, "config": {}},
            ],
            "edges": [
                {"id": "e1-2", "source": "n1", "target": "n2"},
                {"id": "e2-3", "source": "n2", "target": "n3"},
                {"id": "e3-4", "source": "n3", "target": "n4"},
                {"id": "e4-5", "source": "n4", "target": "n5"},
                {"id": "e5-6", "source": "n5", "target": "n6"},
                {"id": "e6-7", "source": "n6", "target": "n7"},
            ],
        },
        {
            "slug": "budget-guardian",
            "name": "Budget Guardian",
            "template_key": "budget_guardian",
            "trigger_type": "budget_updated",
            "schedule_cron": "0 8 * * *",
            "description": "Forecast 30-day purchasing expenses against your active budget and warn managers before funds run short.",
            "nodes": [
                {"id": "n1", "type": "trigger_budget_updated", "label": "Budget / Daily Check", "position": {"x": 40, "y": 130}, "config": {}},
                {"id": "n2", "type": "intel_predict_purchasing", "label": "Forecast 30d Spend", "position": {"x": 325, "y": 130}, "config": {}},
                {"id": "n3", "type": "logic_if_else", "label": "Budget Shortfall > 0?", "position": {"x": 610, "y": 130}, "config": {"field": "budget_shortfall", "op": ">", "value": 0}},
                {"id": "n4", "type": "action_budget_recommendation", "label": "Recommend Budget Adjustment", "position": {"x": 895, "y": 40}, "config": {}},
                {"id": "n5", "type": "approval_budget", "label": "Approve Budget Increase", "position": {"x": 895, "y": 215}, "config": {}},
                {"id": "n6", "type": "action_generate_report", "label": "Log Healthy Budget Status", "position": {"x": 610, "y": 285}, "config": {}},
            ],
            "edges": [
                {"id": "e1-2", "source": "n1", "target": "n2"},
                {"id": "e2-3", "source": "n2", "target": "n3"},
                {"id": "e3-4", "source": "n3", "target": "n4", "condition": "true", "label": "Shortfall"},
                {"id": "e4-5", "source": "n4", "target": "n5"},
                {"id": "e3-6", "source": "n3", "target": "n6", "condition": "false", "label": "Sufficient"},
            ],
        },
        {
            "slug": "inventory-watchdog",
            "name": "Inventory Watchdog",
            "template_key": "inventory_watchdog",
            "trigger_type": "stock_changed",
            "schedule_cron": "*/30 * * * *",
            "description": "Scan stock movements and demand spikes with Isolation Forest and notify warehouse managers of unusual activity.",
            "nodes": [
                {"id": "n1", "type": "trigger_stock_changed", "label": "Stock Activity Trigger", "position": {"x": 40, "y": 110}, "config": {}},
                {"id": "n2", "type": "intel_detect_anomalies", "label": "Isolation Forest Scan", "position": {"x": 325, "y": 110}, "config": {}},
                {"id": "n3", "type": "logic_evaluate_severity", "label": "Evaluate Alert Severity", "position": {"x": 610, "y": 110}, "config": {}},
                {"id": "n4", "type": "action_notify_manager", "label": "Notify Manager", "position": {"x": 895, "y": 110}, "config": {}},
            ],
            "edges": [
                {"id": "e1-2", "source": "n1", "target": "n2"},
                {"id": "e2-3", "source": "n2", "target": "n3"},
                {"id": "e3-4", "source": "n3", "target": "n4"},
            ],
        },
        {
            "slug": "supplier-intelligence",
            "name": "Supplier Intelligence",
            "template_key": "supplier_intelligence",
            "trigger_type": "new_shipment",
            "description": "Detect supplier price deviations or delivery delays and summarize supplier reliability risks.",
            "nodes": [
                {"id": "n1", "type": "trigger_new_shipment", "label": "Shipment Event", "position": {"x": 60, "y": 110}, "config": {}},
                {"id": "n2", "type": "intel_detect_anomalies", "label": "Check Price & Delay Anomalies", "position": {"x": 350, "y": 110}, "config": {}},
                {"id": "n3", "type": "action_generate_report", "label": "Supplier Risk Report", "position": {"x": 640, "y": 110}, "config": {}},
            ],
            "edges": [
                {"id": "e1-2", "source": "n1", "target": "n2"},
                {"id": "e2-3", "source": "n2", "target": "n3"},
            ],
        },
        {
            "slug": "overstock-prevention",
            "name": "Overstock Prevention",
            "template_key": "overstock_prevention",
            "trigger_type": "schedule",
            "description": "Identify overstocked shelves and declining demand, then propose warehouse transfers for manager sign-off.",
            "nodes": [
                {"id": "n1", "type": "trigger_schedule", "label": "Weekly Review", "position": {"x": 40, "y": 40}, "config": {}},
                {"id": "n2", "type": "logic_filter_products", "label": "Find Overstocked SKUs", "position": {"x": 325, "y": 40}, "config": {"rack_color": "blue"}},
                {"id": "n3", "type": "opt_recommend_transfers", "label": "Plan Warehouse Transfers", "position": {"x": 610, "y": 40}, "config": {}},
                {"id": "n4", "type": "action_create_transfer_request", "label": "Stage Transfer Request", "position": {"x": 40, "y": 225}, "config": {}},
                {"id": "n5", "type": "approval_transfer", "label": "Confirm Stock Transfer", "position": {"x": 325, "y": 225}, "config": {}},
            ],
            "edges": [
                {"id": "e1-2", "source": "n1", "target": "n2"},
                {"id": "e2-3", "source": "n2", "target": "n3"},
                {"id": "e3-4", "source": "n3", "target": "n4"},
                {"id": "e4-5", "source": "n4", "target": "n5"},
            ],
        },
        {
            "slug": "daily-warehouse-briefing",
            "name": "Daily Warehouse Briefing",
            "template_key": "daily_warehouse_briefing",
            "trigger_type": "schedule",
            "description": "Summarize demand predictions, financial budget health, and top operational recommendations.",
            "nodes": [
                {"id": "n1", "type": "trigger_schedule", "label": "Morning Schedule", "position": {"x": 60, "y": 110}, "config": {}},
                {"id": "n2", "type": "intel_recommendations", "label": "Compile Daily Intelligence", "position": {"x": 350, "y": 110}, "config": {}},
                {"id": "n3", "type": "action_generate_report", "label": "Publish Daily Briefing", "position": {"x": 640, "y": 110}, "config": {}},
            ],
            "edges": [
                {"id": "e1-2", "source": "n1", "target": "n2"},
                {"id": "e2-3", "source": "n2", "target": "n3"},
            ],
        },
    ]


def ensure_prebuilt_workflows(db: Session) -> None:
    existing = {w.slug: w for w in db.query(Workflow).all()}
    for tpl in _template_definitions():
        if tpl["slug"] in existing:
            wf = existing[tpl["slug"]]
            # Keep built-in template node layouts updated if user hasn't modified node count/topology
            try:
                old_nodes = json.loads(wf.nodes_json)
                if len(old_nodes) == len(tpl["nodes"]):
                    pos_map = {n["id"]: n["position"] for n in tpl["nodes"]}
                    for n in old_nodes:
                        if n.get("id") in pos_map:
                            n["position"] = pos_map[n["id"]]
                    wf.nodes_json = json.dumps(old_nodes)
            except Exception:
                pass
            continue
        db.add(
            Workflow(
                slug=tpl["slug"],
                name=tpl["name"],
                description=tpl["description"],
                template_key=tpl["template_key"],
                is_active=True,
                schedule_cron=tpl.get("schedule_cron"),
                trigger_type=tpl["trigger_type"],
                nodes_json=json.dumps(tpl["nodes"]),
                edges_json=json.dumps(tpl["edges"]),
            )
        )
    db.commit()


def validate_workflow_graph(nodes: list[dict], edges: list[dict]) -> list[str]:
    errors: list[str] = []
    if not nodes:
        return ["Workflow must contain at least one node."]
    node_ids = {n["id"] for n in nodes}
    if len(node_ids) != len(nodes):
        errors.append("Duplicate node IDs detected.")
    for n in nodes:
        if n.get("type") not in VALID_NODE_TYPES:
            errors.append(f"Unsupported node type: {n.get('type')}")
    if not any(n.get("type", "").startswith("trigger_") for n in nodes):
        errors.append("Workflow must include at least one Trigger node.")

    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    indegree: dict[str, int] = {nid: 0 for nid in node_ids}
    for e in edges:
        src, dst = e.get("source"), e.get("target")
        if src not in node_ids or dst not in node_ids:
            errors.append(f"Edge {src} -> {dst} references an unknown node.")
            continue
        adj[src].append(dst)
        indegree[dst] += 1

    # Kahn's algorithm to detect cycles
    q = deque([nid for nid, deg in indegree.items() if deg == 0])
    visited = 0
    while q:
        cur = q.popleft()
        visited += 1
        for nxt in adj[cur]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                q.append(nxt)
    if visited != len(node_ids):
        errors.append("Workflow contains a cycle; graphs must be acyclic (DAG).")
    return errors


def _execute_node(db: Session, node: dict, ctx: dict, execution: WorkflowExecution) -> tuple[str, str, dict]:
    """
    Safe declarative node dispatcher. Never executes arbitrary user code.
    Returns (status, output_summary, output_payload).
    """
    ntype = node["type"]
    cfg = node.get("config") or {}

    if ntype.startswith("trigger_"):
        return "completed", f"Triggered via {execution.trigger_source}.", {"triggered": True}

    if ntype == "intel_predict_demand":
        risks = predict_stockout_probabilities(db)
        ctx["risks"] = risks
        growing = [r for r in risks if r.get("trend_direction") == "increasing"]
        ctx["growing_count"] = len(growing)
        return "completed", f"Evaluated forecasts for {len(risks)} SKUs ({len(growing)} trending upward).", {"skus": len(risks), "growing": len(growing)}

    if ntype in ("intel_stockout_risk", "opt_calculate_replenishment", "opt_prioritize_critical"):
        risks = ctx.get("risks") or predict_stockout_probabilities(db)
        ctx["risks"] = risks
        min_prob = float(cfg.get("min_prob", 30))
        at_risk = [r for r in risks if r["stockout_probability"] >= min_prob or r["rack_color"] in ("red", "yellow")]
        at_risk.sort(key=lambda x: x["stockout_probability"], reverse=True)
        ctx["at_risk"] = at_risk
        ctx["critical_count"] = sum(1 for r in at_risk if r["rack_color"] == "red")
        return "completed", f"Flagged {len(at_risk)} SKUs at risk ({ctx['critical_count']} critical).", {"at_risk_count": len(at_risk), "critical": ctx["critical_count"]}

    if ntype == "intel_detect_anomalies":
        res = run_anomaly_detection(db)
        ctx["anomaly_result"] = res
        ctx["anomaly_count"] = res["anomalies_flagged"]
        return "completed", f"Scanned {res['samples_evaluated']} SKUs; flagged {res['anomalies_flagged']} reviewable alert(s).", {"anomalies": res["anomalies_flagged"]}

    if ntype in ("intel_predict_purchasing", "logic_check_budget"):
        fin = get_financial_overview(db)
        ctx["finance"] = fin
        ctx["available_budget"] = fin["budget"]["available_budget"]
        ctx["expected_30d_cost"] = fin["predictive"]["expected_30d_purchase_cost"]
        ctx["budget_shortfall"] = fin["predictive"]["budget_shortfall"]
        branch = "true" if ctx["budget_shortfall"] > 0 else "false"
        if ntype == "logic_check_budget":
            return (
                "completed",
                f"Available budget ₹{ctx['available_budget']:,.0f} vs ₹{ctx['expected_30d_cost']:,.0f} needed (shortfall ₹{ctx['budget_shortfall']:,.0f}).",
                {"available_budget": ctx["available_budget"], "budget_shortfall": ctx["budget_shortfall"], "_branch": "true"},
            )
        return "completed", f"30-day predicted purchasing spend: ₹{ctx['expected_30d_cost']:,.0f} (shortfall ₹{ctx['budget_shortfall']:,.0f}).", {"branch": branch, **fin["predictive"]}

    if ntype == "intel_recommendations":
        risks = predict_stockout_probabilities(db)
        fin = get_financial_overview(db)
        ctx["risks"] = risks
        ctx["finance"] = fin
        top = [r["plain_headline"] for r in risks if r["rack_color"] in ("red", "yellow")][:3]
        return "completed", f"Compiled daily briefing with {len(top)} priority recommendation(s).", {"highlights": top}

    if ntype in ("logic_if_else", "logic_compare_values"):
        field = cfg.get("field", "budget_shortfall")
        op = cfg.get("op", ">")
        target_val = float(cfg.get("value", 0))
        actual_val = float(ctx.get(field, 0))
        passed = (
            actual_val > target_val if op == ">"
            else actual_val >= target_val if op == ">="
            else actual_val < target_val if op == "<"
            else actual_val == target_val
        )
        return "completed", f"Condition `{field} ({actual_val}) {op} {target_val}` evaluated to {passed}.", {"_branch": "true" if passed else "false", "result": passed}

    if ntype == "logic_filter_products":
        risks = ctx.get("risks") or predict_stockout_probabilities(db)
        color = cfg.get("rack_color", "blue")
        filtered = [r for r in risks if r["rack_color"] == color]
        ctx["filtered_products"] = filtered
        return "completed", f"Filtered {len(filtered)} SKU(s) matching '{color}' status.", {"count": len(filtered)}

    if ntype == "logic_evaluate_severity":
        count = int(ctx.get("anomaly_count", 0))
        sev = "high" if count >= 3 else ("medium" if count >= 1 else "low")
        return "completed", f"Operational alert severity assessed as {sev.upper()} ({count} alert(s)).", {"severity": sev}

    if ntype == "opt_optimize_budget":
        budget_override = cfg.get("budget_limit")
        plan = optimize_purchasing_plan(db, budget_limit=float(budget_override) if budget_override else None)
        ctx["optimization_plan"] = plan
        return (
            "completed",
            f"MILP selected {len(plan['recommended_items'])} SKU(s) totaling ₹{plan['total_recommended_cost']:,.0f} "
            f"(deferred {len(plan['deferred_items'])}, budget limit ₹{plan['budget_limit']:,.0f}).",
            {
                "recommended_count": len(plan["recommended_items"]),
                "deferred_count": len(plan["deferred_items"]),
                "total_cost": plan["total_recommended_cost"],
                "remaining_budget": plan["remaining_budget"],
            },
        )

    if ntype == "opt_recommend_transfers":
        risks = ctx.get("risks") or predict_stockout_probabilities(db)
        by_product: dict[int, list[dict]] = {}
        for r in risks:
            if r.get("is_active"):
                by_product.setdefault(r["product_id"], []).append(r)

        transfers = []
        for pid, slots in by_product.items():
            if len(slots) < 2:
                continue
            donors = [
                s for s in slots
                if (s["rack_color"] == "blue" or s["current_available"] > max(60, s["min_stock_threshold"] * 2))
            ]
            recipients = [
                s for s in slots
                if s["rack_color"] in ("red", "yellow") and s["recommended_reorder_qty"] > 0
            ]
            for dst in recipients:
                donor = next((d for d in donors if d["warehouse_id"] != dst["warehouse_id"] and d["current_available"] > 20), None)
                if donor:
                    surplus = max(0, donor["current_available"] - max(donor["min_stock_threshold"], 25))
                    move_qty = min(surplus, dst["recommended_reorder_qty"], max(10, donor["current_available"] // 3))
                    if move_qty >= 5:
                        transfers.append({
                            "from_warehouse_id": donor["warehouse_id"],
                            "to_warehouse_id": dst["warehouse_id"],
                            "product_id": pid,
                            "sku": dst["sku"],
                            "product_name": dst["product_name"],
                            "quantity": int(move_qty),
                        })
        ctx["recommended_transfers"] = transfers
        msg = (
            f"Identified {len(transfers)} same-SKU cross-warehouse transfer(s)."
            if transfers
            else "No matching-SKU surplus/shortage transfer pairs found across warehouses."
        )
        return "completed", msg, {"transfers": len(transfers)}

    if ntype == "action_create_po_draft":
        plan = ctx.get("optimization_plan") or optimize_purchasing_plan(db)
        ctx["optimization_plan"] = plan
        max_drafts = int(cfg.get("max_drafts", 6))
        drafts = []
        for item in plan["recommended_items"][:max_drafts]:
            draft = PurchaseOrderDraft(
                draft_number=f"POD-{uuid.uuid4().hex[:6].upper()}",
                warehouse_id=item["warehouse_id"],
                product_id=item["product_id"],
                supplier_id=item.get("supplier_id"),
                quantity=item["optimized_qty"],
                unit_cost=item["unit_cost"],
                total_cost=item["estimated_cost"],
                status="pending_approval",
                source="workflow",
                workflow_execution_id=execution.id,
                reason=item["priority_reason"],
            )
            db.add(draft)
            db.flush()
            drafts.append({
                "draft_id": draft.id,
                "draft_number": draft.draft_number,
                "sku": item["sku"],
                "product_name": item["product_name"],
                "warehouse_id": item["warehouse_id"],
                "quantity": draft.quantity,
                "total_cost": draft.total_cost,
            })
        ctx["staged_drafts"] = drafts
        return "completed", f"Staged {len(drafts)} Purchase Order Draft(s) awaiting manager approval.", {"drafts": len(drafts), "total_cost": sum(d["total_cost"] for d in drafts)}

    if ntype == "action_create_transfer_request":
        transfers = ctx.get("recommended_transfers") or []
        created = []
        for tr in transfers[:3]:
            req = StockTransferRequest(
                transfer_number=f"TRF-{uuid.uuid4().hex[:6].upper()}",
                from_warehouse_id=tr["from_warehouse_id"],
                to_warehouse_id=tr["to_warehouse_id"],
                product_id=tr["product_id"],
                quantity=tr["quantity"],
                status="pending_approval",
                reason="Overstock rebalancing transfer prepared by SupplyFlow.",
            )
            db.add(req)
            db.flush()
            created.append({"id": req.id, "transfer_number": req.transfer_number, "quantity": req.quantity})
        ctx["staged_transfers"] = created
        return "completed", f"Staged {len(created)} stock transfer request(s).", {"transfers": len(created)}

    if ntype in ("action_generate_report", "action_notify_manager", "action_budget_recommendation"):
        summary_msg = (
            f"Budget shortfall alert: ₹{ctx.get('budget_shortfall', 0):,.0f} extra needed."
            if ntype == "action_budget_recommendation"
            else f"Operational report generated ({ctx.get('anomaly_count', 0)} anomaly alerts, {ctx.get('critical_count', 0)} critical SKUs)."
        )
        db.add(
            AuditLog(
                actor="supplyflow",
                action=ntype,
                entity_type="workflow_execution",
                entity_id=str(execution.id),
                summary=summary_msg,
            )
        )
        return "completed", summary_msg, {"logged": True}

    if ntype in ("approval_purchase", "approval_transfer", "approval_budget"):
        if ntype == "approval_purchase":
            drafts = ctx.get("staged_drafts") or []
            if not drafts:
                return "completed", "No purchase drafts required approval.", {"skipped_approval": True}
            total_cost = round(sum(d["total_cost"] for d in drafts), 2)
            req = ApprovalRequest(
                approval_type="purchase_order",
                title=f"Approve {len(drafts)} Replenishment Purchase Order(s) (₹{total_cost:,.0f})",
                description="SupplyBrain + SciPy MILP prepared this budget-feasible purchase plan. Approving creates inbound orders and commits funds.",
                status="pending",
                workflow_execution_id=execution.id,
                estimated_cost=total_cost,
                payload_json=json.dumps({"draft_ids": [d["draft_id"] for d in drafts]}),
            )
            db.add(req)
            db.flush()
            return "waiting_approval", f"Paused for manager approval of {len(drafts)} PO draft(s) (₹{total_cost:,.0f}).", {"approval_id": req.id}

        if ntype == "approval_transfer":
            trs = ctx.get("staged_transfers") or []
            if not trs:
                return "completed", "No stock transfers required approval.", {"skipped_approval": True}
            req = ApprovalRequest(
                approval_type="stock_transfer",
                title=f"Confirm {len(trs)} Warehouse Stock Transfer(s)",
                description="Rebalance overstocked inventory toward low-stock shelves.",
                status="pending",
                workflow_execution_id=execution.id,
                estimated_cost=0.0,
                payload_json=json.dumps({"transfer_ids": [t["id"] for t in trs]}),
            )
            db.add(req)
            db.flush()
            return "waiting_approval", "Paused for manager transfer confirmation.", {"approval_id": req.id}

        shortfall = float(ctx.get("budget_shortfall", 0))
        req = ApprovalRequest(
            approval_type="budget_adjustment",
            title=f"Approve Budget Top-Up (+₹{shortfall:,.0f})",
            description="Predicted 30-day purchasing exceeds remaining active budget.",
            status="pending",
            workflow_execution_id=execution.id,
            estimated_cost=shortfall,
            payload_json=json.dumps({"recommended_increase": shortfall}),
        )
        db.add(req)
        db.flush()
        return "waiting_approval", f"Paused for manager approval of +₹{shortfall:,.0f} budget increase.", {"approval_id": req.id}

    raise ValueError(f"Unknown workflow node type: {ntype}")


def _serialize_ctx_for_storage(ctx: dict) -> dict:
    return {k: v for k, v in ctx.items() if k != "risks"}


def _run_dag_loop(
    db: Session,
    wf: Workflow,
    execution: WorkflowExecution,
    nodes: list[dict],
    edges: list[dict],
    queue: deque,
    active_nodes: set[str],
    indeg: dict[str, int],
    ctx: dict,
) -> None:
    node_map = {n["id"]: n for n in nodes}
    adj: dict[str, list[dict]] = {n["id"]: [] for n in nodes}
    for e in edges:
        if e["source"] in adj:
            adj[e["source"]].append(e)

    paused_for_approval = False
    paused_node_id: Optional[str] = None
    last_summary = execution.summary or ""

    while queue:
        nid = queue.popleft()
        node = node_map[nid]
        t0 = time.time()

        if nid not in active_nodes:
            db.add(
                WorkflowNodeLog(
                    execution_id=execution.id,
                    node_id=nid,
                    node_label=node.get("label", nid),
                    node_category=VALID_NODE_TYPES[node["type"]]["category"],
                    status="skipped",
                    output_summary="Skipped due to conditional branch.",
                    duration_ms=0,
                )
            )
        else:
            attempt = 0
            status = "failed"
            out_sum = ""
            out_payload: dict = {}
            while attempt < 2:
                attempt += 1
                try:
                    status, out_sum, out_payload = _execute_node(db, node, ctx, execution)
                    break
                except Exception as exc:
                    if attempt >= 2:
                        raise exc
            last_summary = out_sum
            db.add(
                WorkflowNodeLog(
                    execution_id=execution.id,
                    node_id=nid,
                    node_label=node.get("label", nid),
                    node_category=VALID_NODE_TYPES[node["type"]]["category"],
                    status=status,
                    output_summary=out_sum,
                    output_json=json.dumps(out_payload, default=str),
                    duration_ms=int((time.time() - t0) * 1000),
                )
            )
            branch = out_payload.get("_branch")
            for edge in adj[nid]:
                cond = edge.get("condition")
                if cond is None or branch is None or cond == branch:
                    active_nodes.add(edge["target"])
            if status == "waiting_approval":
                paused_for_approval = True
                paused_node_id = nid

        for edge in adj[nid]:
            tgt = edge["target"]
            indeg[tgt] -= 1
            if indeg[tgt] == 0:
                queue.append(tgt)

        if paused_for_approval:
            break

    saved_ctx = _serialize_ctx_for_storage(ctx)
    if paused_for_approval and paused_node_id:
        saved_ctx["_resume_state"] = {
            "paused_node_id": paused_node_id,
            "queue": list(queue),
            "active_nodes": list(active_nodes),
            "indeg": indeg,
        }
        execution.context_json = json.dumps(saved_ctx, default=str)
        execution.status = "waiting_approval"
        execution.summary = last_summary or "Paused awaiting human approval."
    else:
        saved_ctx.pop("_resume_state", None)
        execution.context_json = json.dumps(saved_ctx, default=str)
        execution.status = "completed"
        execution.summary = last_summary or f"{wf.name} completed successfully."
        execution.finished_at = utcnow()


def execute_workflow(
    db: Session,
    workflow_id: int,
    *,
    trigger_source: str = "manual",
    idempotency_key: Optional[str] = None,
) -> WorkflowExecution:
    wf = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    if not wf:
        raise ValueError(f"Workflow {workflow_id} not found")

    if idempotency_key:
        existing = (
            db.query(WorkflowExecution)
            .filter(WorkflowExecution.workflow_id == wf.id, WorkflowExecution.idempotency_key == idempotency_key)
            .first()
        )
        if existing:
            return existing

    nodes = json.loads(wf.nodes_json)
    edges = json.loads(wf.edges_json)
    errors = validate_workflow_graph(nodes, edges)
    if errors:
        raise ValueError("Invalid workflow graph: " + "; ".join(errors))

    execution = WorkflowExecution(
        workflow_id=wf.id,
        trigger_source=trigger_source,
        idempotency_key=idempotency_key,
        status="running",
        summary=f"Running {wf.name}...",
    )
    db.add(execution)
    db.flush()

    indeg: dict[str, int] = {n["id"]: 0 for n in nodes}
    for e in edges:
        indeg[e["target"]] += 1

    active_nodes = {nid for nid, deg in indeg.items() if deg == 0}
    queue = deque([nid for nid, deg in indeg.items() if deg == 0])
    ctx: dict = {}

    try:
        _run_dag_loop(db, wf, execution, nodes, edges, queue, active_nodes, indeg, ctx)
        db.add(
            AuditLog(
                actor="supplyflow",
                action="workflow_executed",
                entity_type="workflow_execution",
                entity_id=str(execution.id),
                summary=f"[{wf.name}] {execution.summary}",
            )
        )
        db.commit()
        db.refresh(execution)
        return execution

    except Exception as exc:
        db.rollback()
        execution.status = "failed"
        execution.error_message = str(exc)
        execution.summary = f"Execution failed: {exc}"
        execution.finished_at = utcnow()
        db.add(execution)
        db.commit()
        db.refresh(execution)
        return execution


def cancel_workflow_execution(db: Session, execution_id: int) -> WorkflowExecution:
    ex = db.query(WorkflowExecution).filter(WorkflowExecution.id == execution_id).first()
    if not ex:
        raise ValueError(f"Execution {execution_id} not found")
    if ex.status in ("completed", "failed", "cancelled"):
        return ex

    now = utcnow()
    pending_reqs = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.workflow_execution_id == ex.id, ApprovalRequest.status == "pending")
        .all()
    )
    for req in pending_reqs:
        req.status = "rejected"
        req.decided_at = now
        payload = json.loads(req.payload_json or "{}")
        for did in payload.get("draft_ids", []):
            draft = db.query(PurchaseOrderDraft).filter(PurchaseOrderDraft.id == did).first()
            if draft and draft.status == "pending_approval":
                draft.status = "rejected"
                draft.decided_at = now

    ex.status = "cancelled"
    ex.summary = "Cancelled by user (pending approvals closed)."
    ex.finished_at = now
    db.add(
        AuditLog(
            actor="user",
            action="workflow_cancelled",
            entity_type="workflow_execution",
            entity_id=str(ex.id),
            summary=f"Cancelled workflow execution #{ex.id}",
        )
    )
    db.commit()
    db.refresh(ex)
    return ex


def pause_workflow_execution(db: Session, execution_id: int) -> WorkflowExecution:
    ex = db.query(WorkflowExecution).filter(WorkflowExecution.id == execution_id).first()
    if not ex:
        raise ValueError(f"Execution {execution_id} not found")
    if ex.status in ("completed", "failed", "cancelled"):
        raise ValueError(f"Cannot pause an already {ex.status} execution")
    ex.status = "paused"
    ex.summary = f"Paused by user: {ex.summary}"
    db.commit()
    db.refresh(ex)
    return ex


def resume_paused_execution(db: Session, execution_id: int) -> WorkflowExecution:
    ex = db.query(WorkflowExecution).filter(WorkflowExecution.id == execution_id).first()
    if not ex:
        raise ValueError(f"Execution {execution_id} not found")
    if ex.status != "paused":
        return ex
    pending_req = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.workflow_execution_id == ex.id, ApprovalRequest.status == "pending")
        .first()
    )
    if pending_req:
        ex.status = "waiting_approval"
        ex.summary = f"Resumed waiting for approval: {pending_req.title}"
        db.commit()
        db.refresh(ex)
        return ex
    return _continue_from_resume_state(db, ex, "Resumed execution")


def _continue_from_resume_state(db: Session, ex: WorkflowExecution, note: str) -> WorkflowExecution:
    wf = ex.workflow
    saved_ctx = json.loads(ex.context_json or "{}")
    rs = saved_ctx.pop("_resume_state", None)
    if not wf or not rs:
        ex.status = "completed"
        ex.summary = note
        ex.finished_at = utcnow()
        db.commit()
        db.refresh(ex)
        return ex

    nodes = json.loads(wf.nodes_json)
    edges = json.loads(wf.edges_json)
    queue = deque(rs.get("queue", []))
    active_nodes = set(rs.get("active_nodes", []))
    indeg = {k: int(v) for k, v in rs.get("indeg", {}).items()}
    paused_nid = rs.get("paused_node_id")

    # Unlock edges directly downstream of paused node
    for e in edges:
        if e["source"] == paused_nid:
            cond = e.get("condition")
            if cond is None or cond == "true":
                active_nodes.add(e["target"])
            # Note: target was already decremented when paused_nid completed in loop
            if indeg.get(e["target"], 0) <= 0 and e["target"] not in queue:
                queue.append(e["target"])

    if queue:
        ex.status = "running"
        _run_dag_loop(db, wf, ex, nodes, edges, queue, active_nodes, indeg, saved_ctx)
    else:
        ex.context_json = json.dumps(saved_ctx, default=str)
        ex.status = "completed"
        ex.summary = note
        ex.finished_at = utcnow()
    db.commit()
    db.refresh(ex)
    return ex


def decide_approval_request(db: Session, approval_id: int, approve: bool) -> ApprovalRequest:
    """
    Explicit human authorization checkpoint.
    Only when approved does SupplyOS create real Purchase Orders / commit budget / execute stock transfers.
    """
    req = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
    if not req:
        raise ValueError(f"Approval request {approval_id} not found")
    if req.status != "pending":
        raise ValueError(f"Approval request is already {req.status}")

    payload = json.loads(req.payload_json or "{}")
    now = utcnow()

    if not approve:
        req.status = "rejected"
        req.decided_at = now
        if req.approval_type == "purchase_order":
            for did in payload.get("draft_ids", []):
                draft = db.query(PurchaseOrderDraft).filter(PurchaseOrderDraft.id == did).first()
                if draft and draft.status == "pending_approval":
                    draft.status = "rejected"
                    draft.decided_at = now
        if req.workflow_execution_id:
            ex = db.query(WorkflowExecution).filter(WorkflowExecution.id == req.workflow_execution_id).first()
            if ex and ex.status in ("waiting_approval", "paused"):
                ex.status = "cancelled"
                ex.summary = "Rejected by manager at approval checkpoint."
                ex.finished_at = now
        from app.models import AutopilotDecision
        for ap_dec in db.query(AutopilotDecision).filter(AutopilotDecision.approval_request_id == req.id).all():
            ap_dec.status = "rejected"
        db.add(AuditLog(actor="user", action="approval_rejected", entity_type="approval_request", entity_id=str(req.id), summary=f"Rejected: {req.title}"))
        db.commit()
        db.refresh(req)
        return req

    # Approved! Execute real transactional updates
    if req.approval_type == "purchase_order":
        fin = get_financial_overview(db)
        avail = fin["budget"]["available_budget"]
        drafts = [db.query(PurchaseOrderDraft).filter(PurchaseOrderDraft.id == did).first() for did in payload.get("draft_ids", [])]
        drafts = [d for d in drafts if d and d.status == "pending_approval"]
        total_req = sum(d.total_cost for d in drafts)
        if total_req > avail + 1e-2:
            raise ValueError(f"Insufficient available budget (₹{avail:,.2f}) to approve PO drafts totaling ₹{total_req:,.2f}. Increase budget or reject some drafts.")

        for d in drafts:
            ord_obj = create_order_with_shipment(
                db,
                OrderCreate(
                    direction="inbound",
                    warehouse_id=d.warehouse_id,
                    supplier_id=d.supplier_id,
                    counterpart_name=d.supplier.name if d.supplier else "Approved Supplier",
                    destination_city=d.warehouse.city if d.warehouse else "Local",
                    destination_country=d.warehouse.country if d.warehouse else "",
                    priority="urgent",
                    expected_date=date.today() + timedelta(days=d.supplier.lead_time_days if d.supplier else 5),
                    notes=f"Approved from {d.draft_number}: {d.reason}",
                    items=[OrderItemInput(product_id=d.product_id, quantity=d.quantity)],
                ),
            )
            d.status = "approved"
            d.approved_order_id = ord_obj.id
            d.decided_at = now

    elif req.approval_type == "stock_transfer":
        for tid in payload.get("transfer_ids", []):
            tr = db.query(StockTransferRequest).filter(StockTransferRequest.id == tid).first()
            if not tr or tr.status != "pending_approval":
                continue
            src_inv = db.query(InventoryRecord).filter_by(warehouse_id=tr.from_warehouse_id, product_id=tr.product_id).first()
            if not src_inv or src_inv.quantity_on_hand < tr.quantity:
                raise ValueError("Source warehouse no longer has sufficient stock for transfer.")
            src_inv.quantity_on_hand -= tr.quantity
            dst_inv = db.query(InventoryRecord).filter_by(warehouse_id=tr.to_warehouse_id, product_id=tr.product_id).first()
            if not dst_inv:
                dst_inv = InventoryRecord(
                    warehouse_id=tr.to_warehouse_id,
                    product_id=tr.product_id,
                    aisle="D",
                    rack=4,
                    level=1,
                    bin=1,
                    quantity_on_hand=0,
                    max_capacity=500,
                    is_active=True,
                )
                db.add(dst_inv)
                db.flush()
            dst_inv.quantity_on_hand += tr.quantity
            db.add(StockMovement(warehouse_id=tr.from_warehouse_id, product_id=tr.product_id, movement_type="transfer", quantity_delta=-tr.quantity, quantity_after=src_inv.quantity_on_hand, reference=tr.transfer_number, notes="Approved outbound transfer"))
            db.add(StockMovement(warehouse_id=tr.to_warehouse_id, product_id=tr.product_id, movement_type="transfer", quantity_delta=tr.quantity, quantity_after=dst_inv.quantity_on_hand, reference=tr.transfer_number, notes="Approved inbound transfer"))
            tr.status = "completed"
            tr.completed_at = now

    elif req.approval_type == "budget_adjustment":
        from app.services.finance_service import get_active_budget, set_budget
        cur = get_active_budget(db)
        inc = float(payload.get("recommended_increase", 50000.0))
        set_budget(db, name=cur.name, total_budget=cur.total_budget + inc, period_type=cur.period_type, start_date=cur.start_date, end_date=cur.end_date)

    req.status = "approved"
    req.decided_at = now
    # Sync any linked AutopilotDecision record
    from app.models import AutopilotDecision
    for ap_dec in db.query(AutopilotDecision).filter(AutopilotDecision.approval_request_id == req.id).all():
        ap_dec.status = "approved"

    if req.workflow_execution_id:
        ex = db.query(WorkflowExecution).filter(WorkflowExecution.id == req.workflow_execution_id).first()
        if ex and ex.status in ("waiting_approval", "paused"):
            db.add(
                WorkflowNodeLog(
                    execution_id=ex.id,
                    node_id="approval_completed",
                    node_label="Manager Approval Granted",
                    node_category="approval",
                    status="completed",
                    output_summary=f"Authorized and committed: {req.title}",
                    duration_ms=1,
                )
            )
            db.flush()
            _continue_from_resume_state(db, ex, f"Approved by manager: {req.title}")

    db.add(AuditLog(actor="user", action="approval_granted", entity_type="approval_request", entity_id=str(req.id), summary=f"Approved: {req.title}"))
    db.commit()
    db.refresh(req)
    return req
