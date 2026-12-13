import json
import re
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AnomalyAlert, AuditLog, ForecastModelRun, Order, Product, Warehouse, Workflow
from app.services.finance_service import get_financial_overview
from app.services.optimizer_engine import optimize_purchasing_plan
from app.services.risk_engine import evaluate_inventory_risks, get_latest_trained_runs
from app.services.security import decrypt_secret, encrypt_secret
from app.services.supply_brain import predict_stockout_probabilities
from app.services.workflow_engine import ensure_prebuilt_workflows


def _mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}...{key[-4:]}"


def load_copilot_config() -> dict:
    path = settings.copilot_config_path
    if not path.exists():
        return {
            "api_endpoint": "https://api.openai.com/v1/chat/completions",
            "api_key": "",
            "model": "gpt-4o-mini",
        }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {
            "api_endpoint": data.get("api_endpoint", "https://api.openai.com/v1/chat/completions"),
            "api_key": decrypt_secret(data.get("api_key", "")),
            "model": data.get("model", "gpt-4o-mini"),
        }
    except Exception:
        return {
            "api_endpoint": "https://api.openai.com/v1/chat/completions",
            "api_key": "",
            "model": "gpt-4o-mini",
        }


def save_copilot_config(api_endpoint: str, api_key: Optional[str], model: str) -> dict:
    current = load_copilot_config()
    raw_key = current["api_key"] if (api_key is None or api_key.strip() == "") else api_key.strip()
    payload = {
        "api_endpoint": api_endpoint.strip(),
        "api_key": encrypt_secret(raw_key) if raw_key else "",
        "model": model.strip(),
    }
    settings.copilot_config_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return get_public_copilot_config()


def get_public_copilot_config() -> dict:
    cfg = load_copilot_config()
    return {
        "api_endpoint": cfg["api_endpoint"],
        "model": cfg["model"],
        "has_api_key": bool(cfg["api_key"]),
        "masked_key": _mask_key(cfg["api_key"]),
    }


def build_grounded_context(db: Session, warehouse_id: Optional[int] = None) -> dict:
    risks = predict_stockout_probabilities(db, evaluate_inventory_risks(db, warehouse_id=warehouse_id))
    warehouses = db.query(Warehouse).all()
    latest_runs = get_latest_trained_runs(db)
    open_orders = db.query(Order).filter(Order.status.in_(["pending", "confirmed", "in_transit"])).all()
    fin = get_financial_overview(db, warehouse_id=warehouse_id)
    anomalies = db.query(AnomalyAlert).filter(AnomalyAlert.status == "open").order_by(AnomalyAlert.detected_at.desc()).limit(8).all()

    critical = [r for r in risks if r["severity"] == "critical"]
    high = [r for r in risks if r["severity"] == "high"]
    excess = [r for r in risks if r["severity"] == "excess"]
    restock_needed = sorted([r for r in risks if r["recommended_reorder_qty"] > 0], key=lambda x: x["recommended_reorder_qty"], reverse=True)

    increasing = []
    for r in risks:
        run: Optional[ForecastModelRun] = latest_runs.get(r["product_id"])
        if run and run.status == "trained" and run.trend_direction == "increasing":
            increasing.append({
                "sku": r["sku"],
                "product_name": r["product_name"],
                "warehouse": r["warehouse_code"],
                "trend_slope": run.trend_slope,
                "forecast_30d_demand": r["forecast_30d_demand"],
            })

    return {
        "total_skus_monitored": len(risks),
        "trained_models_count": sum(1 for r in latest_runs.values() if r.status == "trained"),
        "open_orders_count": len(open_orders),
        "finance": fin,
        "open_anomalies": [{"title": a.title, "explanation": a.explanation, "severity": a.severity} for a in anomalies],
        "warehouses": [
            {
                "code": w.code,
                "name": w.name,
                "city": w.city,
            }
            for w in warehouses
        ],
        "critical_stockouts": [
            {
                "sku": r["sku"],
                "name": r["product_name"],
                "warehouse": r["warehouse_code"],
                "available": r["current_available"],
                "incoming": r["incoming_qty"],
                "coverage_days": r["coverage_days"],
                "stockout_probability": r["stockout_probability"],
                "forecast_7d": r["forecast_7d_demand"],
                "recommended_reorder_qty": r["recommended_reorder_qty"],
                "explanation": r["plain_explanation"],
            }
            for r in critical[:10]
        ],
        "approaching_shortage": [
            {
                "sku": r["sku"],
                "name": r["product_name"],
                "warehouse": r["warehouse_code"],
                "available": r["current_available"],
                "coverage_days": r["coverage_days"],
                "stockout_probability": r["stockout_probability"],
                "recommended_reorder_qty": r["recommended_reorder_qty"],
            }
            for r in high[:10]
        ],
        "top_restock_recommendations": [
            {
                "sku": r["sku"],
                "name": r["product_name"],
                "warehouse": r["warehouse_code"],
                "reorder_qty": r["recommended_reorder_qty"],
                "reason": r["recommendation_reason"],
            }
            for r in restock_needed[:10]
        ],
        "excess_inventory": [
            {
                "sku": r["sku"],
                "name": r["product_name"],
                "warehouse": r["warehouse_code"],
                "available": r["current_available"],
                "coverage_days": r["coverage_days"],
            }
            for r in excess[:8]
        ],
        "increasing_demand_products": increasing[:10],
    }


def _run_controlled_tool_if_matched(db: Session, question: str, ctx: dict) -> Optional[dict]:
    """
    Controlled backend tool dispatcher for SupplyOS 2.0 Copilot.
    Never invents numbers; computes optimization, anomaly queries, or workflow drafts via real backend engines.
    Consequential actions return a `proposed_action` requiring explicit user confirmation.
    """
    q = question.lower()

    # Tool 1: Budget-aware MILP optimization ("Optimize purchases using a budget of ₹50,000")
    if "optimize" in q and ("budget" in q or "purchas" in q or "₹" in q or "rs" in q or re.search(r"\d{4,}", q)):
        nums = re.findall(r"[\d,]+(?:\.\d+)?", q.replace("₹", ""))
        budget_val = float(nums[0].replace(",", "")) if nums else float(ctx["finance"]["budget"]["available_budget"])
        plan = optimize_purchasing_plan(db, budget_limit=budget_val)
        lines = [
            f"**MILP Purchase Optimization for ₹{plan['budget_limit']:,.0f} Budget:**",
            f"- **Recommended Spend:** ₹{plan['total_recommended_cost']:,.0f} across **{len(plan['recommended_items'])}** prioritized SKU(s)",
            f"- **Remaining Budget:** ₹{plan['remaining_budget']:,.0f} | **Deferred SKUs:** {len(plan['deferred_items'])}",
            f"- **Expected Margin Protected:** ₹{plan['expected_profit_protected']:,.0f}",
        ]
        for it in plan["recommended_items"][:6]:
            lines.append(
                f"  - **{it['sku']} ({it['product_name']})**: Order **{it['optimized_qty']} units** "
                f"(₹{it['estimated_cost']:,.0f}, {it['stockout_probability']}% stockout risk)"
            )
        cards = [
            {
                "title": f"{it['sku']} · {it['product_name']}",
                "subtitle": f"Order {it['optimized_qty']} units (₹{it['estimated_cost']:,.0f})",
                "badge": f"{it['stockout_probability']}% risk",
                "badge_color": "red" if it["stockout_probability"] >= 60 else "yellow",
                "navigate_tab": "finance",
            }
            for it in plan["recommended_items"][:4]
        ]
        return {
            "answer": "\n".join(lines),
            "proposed_action": {
                "type": "run_replenishment_workflow",
                "label": f"Stage PO Drafts for ₹{plan['budget_limit']:,.0f} Plan (Requires Approval)",
                "budget_limit": plan["budget_limit"],
            },
            "cards": cards,
            "navigate_to": "finance",
        }

    # Tool 1b: Isolated What-If simulation via Copilot ("simulate a 40% budget cut" / "simulate demand surge")
    if "simulate" in q or "what if" in q or "what-if" in q:
        nums = re.findall(r"(\d+)", q)
        pct = float(nums[0]) if nums else 40.0
        pct = min(200.0, max(10.0, pct))
        base_b = float(ctx["finance"]["budget"]["available_budget"])
        sim_b = round(base_b * max(0.15, 1.0 - pct / 100.0), 2) if ("budget" in q or "cut" in q or "reduc" in q) else base_b
        sim_plan = optimize_purchasing_plan(db, budget_limit=sim_b)
        ans = (
            f"**Isolated What-If Simulation ({pct:.0f}% impact, zero operational DB changes):**\n"
            f"- **Simulated Purchasing Ceiling:** ₹{sim_b:,.0f} (vs live ₹{base_b:,.0f})\n"
            f"- **MILP Feasible Coverage:** Funds **{len(sim_plan['recommended_items'])}** critical SKU(s) totaling ₹{sim_plan['total_recommended_cost']:,.0f}, deferring **{len(sim_plan['deferred_items'])}** item(s).\n"
            f"- **Margin Protected:** ₹{sim_plan['expected_profit_protected']:,.0f}"
        )
        return {
            "answer": ans,
            "cards": [
                {
                    "title": f"{it['sku']} ({it['product_name']})",
                    "subtitle": f"Simulated qty {it['optimized_qty']} · ₹{it['estimated_cost']:,.0f}",
                    "badge": f"{it['stockout_probability']}% risk",
                    "badge_color": "red",
                    "navigate_tab": "intelligence",
                }
                for it in sim_plan["recommended_items"][:3]
            ],
            "navigate_to": "intelligence",
        }

    # Tool 2: Create / draft an automation workflow ("Create an automation that checks shortages every morning")
    if ("create" in q or "draft" in q or "build" in q) and ("automation" in q or "workflow" in q):
        ensure_prebuilt_workflows(db)
        wf_draft = {
            "name": "Morning Shortage & Budget Check",
            "description": "Drafted by SupplyOS Copilot: checks morning stockout risk, validates budget, and stages PO drafts for manager approval.",
            "trigger_type": "schedule",
            "schedule_cron": "0 7 * * *",
            "nodes": [
                {"id": "n1", "type": "trigger_schedule", "label": "Every Morning (7 AM)", "position": {"x": 60, "y": 140}, "config": {}},
                {"id": "n2", "type": "intel_stockout_risk", "label": "Check Stockout Risks", "position": {"x": 320, "y": 140}, "config": {"min_prob": 35}},
                {"id": "n3", "type": "logic_check_budget", "label": "Check Available Budget", "position": {"x": 580, "y": 140}, "config": {}},
                {"id": "n4", "type": "opt_optimize_budget", "label": "Optimize Within Budget", "position": {"x": 840, "y": 140}, "config": {}},
                {"id": "n5", "type": "action_create_po_draft", "label": "Create PO Drafts", "position": {"x": 1100, "y": 140}, "config": {}},
                {"id": "n6", "type": "approval_purchase", "label": "Request Manager Approval", "position": {"x": 1360, "y": 140}, "config": {}},
            ],
            "edges": [
                {"id": "e1", "source": "n1", "target": "n2"},
                {"id": "e2", "source": "n2", "target": "n3"},
                {"id": "e3", "source": "n3", "target": "n4"},
                {"id": "e4", "source": "n4", "target": "n5"},
                {"id": "e5", "source": "n5", "target": "n6"},
            ],
        }
        return {
            "answer": (
                "**Drafted Automation: Morning Shortage & Budget Check**\n"
                "1. Scheduled daily trigger (`0 7 * * *`)\n"
                "2. LightGBM stockout risk check\n"
                "3. Available purchasing budget check\n"
                "4. SciPy MILP purchase optimization\n"
                "5. Stage PO drafts + Manager Approval checkpoint\n\n"
                "Click **Confirm & Save Workflow** below to add this automation to SupplyFlow."
            ),
            "proposed_action": {
                "type": "save_workflow_draft",
                "label": "Confirm & Save Workflow",
                "workflow": wf_draft,
            },
        }

    # Tool 3: Unusual inventory / anomaly activity
    if any(k in q for k in ("unusual", "anomal", "suspicious", "spike", "discrepanc")):
        anomalies = ctx["open_anomalies"]
        if not anomalies:
            res = run_anomaly_detection(db)
            anomalies = res["alerts"]
        if not anomalies:
            return {"answer": "Isolation Forest scanned recent movements, demand, and expenses—no unusual activity alerts are open right now."}
        lines = ["**Reviewable Unusual Activity Alerts (Isolation Forest):**"]
        for a in anomalies[:6]:
            lines.append(f"- **[{a['severity'].upper()}] {a['title']}** — {a['explanation']}")
        return {
            "answer": "\n".join(lines),
            "cards": [
                {
                    "title": a["title"],
                    "subtitle": a["explanation"],
                    "badge": a["severity"],
                    "badge_color": "red" if a["severity"] == "high" else "yellow",
                    "navigate_tab": "intelligence",
                }
                for a in anomalies[:4]
            ],
            "navigate_to": "intelligence",
        }

    # Tool 4: Reduce purchasing expenses
    if "reduce" in q and ("expense" in q or "cost" in q or "spend" in q):
        excess = ctx["excess_inventory"]
        fin = ctx["finance"]
        lines = [
            "**Ways to Reduce Next Month's Purchasing Expenses:**",
            f"- **Pause Overstocked Reorders:** ₹{fin['predictive']['overstock_capital_exposure']:,.0f} is currently tied up in overstocked shelves ({len(excess)} SKU(s) with >75 days coverage).",
            "- **Prioritize High-Margin Critical SKUs via MILP:** Use the Budget Optimizer in Finance to defer low-urgency items when funds are tight.",
        ]
        for ex in excess[:4]:
            lines.append(f"  - Hold orders for **{ex['sku']} ({ex['name']})** at {ex['warehouse']} (~{ex['coverage_days']} days supply on hand).")
        return {
            "answer": "\n".join(lines),
            "cards": [
                {
                    "title": a["title"],
                    "subtitle": a["explanation"],
                    "badge": a["severity"],
                    "badge_color": "red" if a["severity"] == "high" else "yellow",
                    "navigate_tab": "intelligence",
                }
                for a in anomalies[:4]
            ],
            "navigate_to": "intelligence",
        }

    return None


def _local_grounded_answer(question: str, ctx: dict) -> str:
    q = question.lower()
    if any(k in q for k in ("why", "predicted to run out", "explain")):
        items = ctx["critical_stockouts"] + ctx["approaching_shortage"]
        if not items:
            return "All products currently show healthy coverage across your warehouses."
        top = items[0]
        return (
            f"**Why {top['sku']} ({top['name']}) is at risk:**\n"
            f"- Available stock at `{top['warehouse']}` is **{top['available']} units** "
            f"(~{top['coverage_days']} days left; LightGBM stockout probability: **{top['stockout_probability']}%**).\n"
            f"- {top.get('explanation', '')} Recommended reorder: **{top['recommended_reorder_qty']} units**."
        )

    if any(k in q for k in ("run out", "stockout", "next week", "shortage", "critical")):
        items = ctx["critical_stockouts"] + ctx["approaching_shortage"]
        if not items:
            return "All monitored SKUs currently have healthy stock coverage beyond the next 7 days based on cached demand forecasts."
        lines = ["**Products at Risk of Stockout / Shortage:**"]
        for it in items[:8]:
            lines.append(
                f"- **{it['sku']} ({it['name']})** at `{it['warehouse']}`: {it['available']} units available "
                f"(~{it['coverage_days']}d coverage, {it['stockout_probability']}% risk). Recommended reorder: **{it['recommended_reorder_qty']} units**."
            )
        return "\n".join(lines)

    if any(k in q for k in ("restock", "reorder", "buy", "order today")):
        recs = ctx["top_restock_recommendations"]
        if not recs:
            return "No immediate replenishments are required right now; net inventory positions satisfy safety stock and lead-time demand."
        lines = ["**Priority Replenishment Recommendations:**"]
        for r in recs[:7]:
            lines.append(f"- **{r['sku']} ({r['name']})** [{r['warehouse']}]: Reorder **{r['reorder_qty']} units** — {r['reason']}")
        return "\n".join(lines)

    if any(k in q for k in ("increasing", "trend", "growing", "demand")):
        inc = ctx["increasing_demand_products"]
        if not inc:
            return f"Currently {ctx['trained_models_count']} product models are trained with no strongly increasing trends detected."
        lines = ["**Products with Increasing Demand Trend:**"]
        for p in inc[:8]:
            lines.append(
                f"- **{p['sku']} ({p['product_name']})** [{p['warehouse']}]: Slope `+{p['trend_slope']}/day`, "
                f"30-day forecast: **{p['forecast_30d_demand']} units**."
            )
        return "\n".join(lines)

    fin = ctx["finance"]
    lines = [
        "**SupplyOS Operational Briefing:**",
        f"- **Inventory Monitored:** {ctx['total_skus_monitored']} SKUs | **Open Orders:** {ctx['open_orders_count']} | **Open Anomalies:** {len(ctx['open_anomalies'])}",
        f"- **Available Purchasing Budget:** ₹{fin['budget']['available_budget']:,.0f} of ₹{fin['budget']['total_budget']:,.0f} (30d predicted need: ₹{fin['predictive']['expected_30d_purchase_cost']:,.0f})",
        f"- **Shortage Alerts:** {len(ctx['critical_stockouts'])} critical, {len(ctx['approaching_shortage'])} approaching low stock.",
    ]
    return "\n".join(lines)


async def ask_copilot(
    db: Session,
    question: str,
    warehouse_id: Optional[int] = None,
    page_context: Optional[str] = None,
    history: Optional[list[dict]] = None,
) -> dict:
    ctx = build_grounded_context(db, warehouse_id=warehouse_id)
    if page_context:
        ctx["active_page"] = page_context
    tool_res = _run_controlled_tool_if_matched(db, question, ctx)
    if tool_res is not None:
        return {
            "answer": tool_res["answer"],
            "mode": "local_grounded_fallback",
            "model_used": "supplyos-controlled-tools",
            "context_summary": {
                "skus_monitored": ctx["total_skus_monitored"],
                "trained_models": ctx["trained_models_count"],
                "critical_stockouts": len(ctx["critical_stockouts"]),
            },
            "proposed_action": tool_res.get("proposed_action"),
            "cards": tool_res.get("cards", []),
            "navigate_to": tool_res.get("navigate_to"),
        }

    cfg = load_copilot_config()
    if not cfg["api_key"] or not cfg["api_endpoint"]:
        local_cards = [
            {
                "title": f"{it['sku']} · {it['name']}",
                "subtitle": f"{it['available']} left (~{it['coverage_days']}d) · Suggest +{it['recommended_reorder_qty']}u",
                "badge": f"{it['stockout_probability']}% risk",
                "badge_color": "red",
                "navigate_tab": "warehouse",
            }
            for it in ctx["critical_stockouts"][:3]
        ]
        return {
            "answer": _local_grounded_answer(question, ctx),
            "mode": "local_grounded_fallback",
            "model_used": "supplyos-local-explainer",
            "context_summary": {
                "skus_monitored": ctx["total_skus_monitored"],
                "trained_models": ctx["trained_models_count"],
                "critical_stockouts": len(ctx["critical_stockouts"]),
            },
            "proposed_action": None,
            "cards": local_cards,
            "navigate_to": None,
        }

    system_prompt = (
        "You are SupplyOS Copilot, an enterprise warehouse operating system assistant. "
        "Explain ML forecasts, LightGBM stockout risks, Isolation Forest anomalies, and SupplyFinance budgets clearly. "
        "ONLY cite SKUs, numbers, and metrics present in the JSON context below. Never invent records or execute purchases without confirmation.\n\n"
        f"LIVE CONTEXT:\n{json.dumps(ctx, indent=2, default=str)}"
    )

    chat_msgs = [{"role": "system", "content": system_prompt}]
    for h in (history or [])[-8:]:
        r = h.get("role")
        c = h.get("content")
        if r in ("user", "assistant") and isinstance(c, str) and c.strip():
            chat_msgs.append({"role": r, "content": c[:1200]})
    chat_msgs.append({"role": "user", "content": question})

    headers = {"Authorization": f"Bearer {cfg['api_key']}", "Content-Type": "application/json"}
    body = {
        "model": cfg["model"],
        "messages": chat_msgs,
        "temperature": 0.2,
        "max_tokens": 600,
    }

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(cfg["api_endpoint"], headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
            return {
                "answer": data["choices"][0]["message"]["content"],
                "mode": "external_llm",
                "model_used": cfg["model"],
                "context_summary": {
                    "skus_monitored": ctx["total_skus_monitored"],
                    "trained_models": ctx["trained_models_count"],
                    "critical_stockouts": len(ctx["critical_stockouts"]),
                },
                "proposed_action": None,
                "cards": [],
                "navigate_to": None,
            }
    except Exception as exc:
        fallback = _local_grounded_answer(question, ctx)
        return {
            "answer": f"*External LLM unavailable ({exc}); using SupplyOS grounded explainer:*\n\n{fallback}",
            "mode": "local_grounded_fallback",
            "model_used": "supplyos-local-explainer",
            "context_summary": {
                "skus_monitored": ctx["total_skus_monitored"],
                "trained_models": ctx["trained_models_count"],
                "critical_stockouts": len(ctx["critical_stockouts"]),
            },
            "proposed_action": None,
            "cards": [],
            "navigate_to": None,
        }
