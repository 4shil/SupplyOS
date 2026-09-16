import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models import (
    ApprovalRequest,
    AuditLog,
    AutopilotConfig,
    AutopilotDecision,
    ForecastModelRun,
    Product,
    PurchaseOrderDraft,
    RiskModelRun,
    StockTransferRequest,
    utcnow,
)
from app.services.finance_service import get_financial_overview
from app.services.optimizer_engine import optimize_purchasing_plan
from app.services.risk_engine import evaluate_inventory_risks, get_latest_trained_runs
from app.services.supply_brain import predict_stockout_probabilities, run_anomaly_detection


def get_or_create_autopilot_config(db: Session) -> AutopilotConfig:
    cfg = db.query(AutopilotConfig).order_by(AutopilotConfig.id.asc()).first()
    if not cfg:
        cfg = AutopilotConfig(
            enabled=True,
            objective="balanced",
            max_cycle_budget=75000.0,
            interval_minutes=15,
            auto_stage_po=True,
            auto_stage_transfers=True,
            require_approval=True,
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def update_autopilot_config(
    db: Session,
    *,
    enabled: Optional[bool] = None,
    objective: Optional[str] = None,
    max_cycle_budget: Optional[float] = None,
    interval_minutes: Optional[int] = None,
    auto_stage_po: Optional[bool] = None,
    auto_stage_transfers: Optional[bool] = None,
    require_approval: Optional[bool] = None,
) -> AutopilotConfig:
    cfg = get_or_create_autopilot_config(db)
    if enabled is not None:
        cfg.enabled = enabled
    if objective in ("prevent_stockouts", "conserve_cash", "balanced"):
        cfg.objective = objective
    if max_cycle_budget is not None:
        if max_cycle_budget <= 0 or max_cycle_budget > 100_000_000:
            raise ValueError("Autopilot max_cycle_budget must be between 1 and 100,000,000")
        cfg.max_cycle_budget = round(float(max_cycle_budget), 2)
    if interval_minutes is not None:
        cfg.interval_minutes = max(1, min(1440, int(interval_minutes)))
    if auto_stage_po is not None:
        cfg.auto_stage_po = auto_stage_po
    if auto_stage_transfers is not None:
        cfg.auto_stage_transfers = auto_stage_transfers
    if require_approval is not None:
        cfg.require_approval = require_approval

    cfg.updated_at = utcnow()
    db.add(
        AuditLog(
            actor="user",
            action="autopilot_configured",
            entity_type="autopilot_config",
            entity_id=str(cfg.id),
            summary=f"Autopilot updated: {'ON' if cfg.enabled else 'OFF'} · objective={cfg.objective} · cap ₹{float(cfg.max_cycle_budget):,.0f}",
        )
    )
    db.commit()
    db.refresh(cfg)
    return cfg


def _compute_provenance_and_confidence(db: Session, risks: list[dict]) -> tuple[str, float, bool]:
    """Compute honest model provenance string, fallback status, and coverage-based confidence."""
    latest_forecasts = get_latest_trained_runs(db)
    trained_fc = sum(1 for r in latest_forecasts.values() if r.status == "trained")
    total_prods = max(1, db.query(Product).filter(Product.is_archived == False).count())
    risk_run = db.query(RiskModelRun).order_by(RiskModelRun.id.desc()).first()
    lgb_ok = bool(risk_run and risk_run.status == "trained")

    parts = []
    if trained_fc > 0:
        parts.append(f"Prophet ({trained_fc}/{total_prods} SKUs)")
    else:
        parts.append("Historical Moving Avg Fallback")

    if lgb_ok:
        parts.append(f"LightGBM (F1={risk_run.f1})")
    else:
        parts.append("Coverage Heuristic Fallback")

    parts.append("Isolation Forest")
    parts.append("SciPy HiGHS MILP")

    fallback_active = (trained_fc == 0) or (not lgb_ok)
    fc_ratio = trained_fc / total_prods
    lgb_score = float(risk_run.pr_auc or 0.65) if lgb_ok else 0.55
    conf_pct = round(min(96.0, max(42.0, (0.55 * fc_ratio + 0.45 * lgb_score) * 100.0)), 1)
    return " + ".join(parts), conf_pct, fallback_active


def run_autopilot_cycle(db: Session, *, trigger_source: str = "manual") -> dict:
    """
    Continuous/periodic SupplyOS Autopilot monitoring pass.
    Observes Prophet forecasts, LightGBM risk, Isolation Forest anomalies, SupplyFinance budget,
    and same-SKU transfer pairs; stages explainable decisions & approval checkpoints without unauthorized spend.
    """
    cfg = get_or_create_autopilot_config(db)
    fin = get_financial_overview(db)
    raw_risks = evaluate_inventory_risks(db)
    risks = predict_stockout_probabilities(db, raw_risks)
    provenance_str, conf_pct, fallback_active = _compute_provenance_and_confidence(db, risks)

    # Clear previous unapproved 'prepared' decisions cleanly only if not linked to pending user approval
    # Avoid duplicating pending decisions if pending approvals already cover an identical replenishment cycle
    existing_pending_po = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.approval_type == "purchase_order", ApprovalRequest.status == "pending")
        .first()
    )

    decisions_created: list[AutopilotDecision] = []

    # 1. Determine objective-adjusted cycle budget
    avail_budget = float(fin["budget"]["available_budget"])
    cycle_cap = float(cfg.max_cycle_budget)
    if cfg.objective == "conserve_cash":
        effective_budget = min(avail_budget, cycle_cap * 0.65)
    elif cfg.objective == "prevent_stockouts":
        effective_budget = min(avail_budget, cycle_cap * 1.25)
    else:
        effective_budget = min(avail_budget, cycle_cap)
    effective_budget = max(0.0, round(effective_budget, 2))

    # 2. Run real MILP purchasing plan
    plan = optimize_purchasing_plan(db, budget_limit=effective_budget)
    at_risk_skus = [r for r in risks if r["rack_color"] in ("red", "yellow")]

    if cfg.auto_stage_po and plan["recommended_items"] and existing_pending_po is None:
        max_drafts = 4 if cfg.objective == "conserve_cash" else 6
        draft_ids: list[int] = []
        draft_summaries: list[str] = []
        total_cost = 0.0
        for item in plan["recommended_items"][:max_drafts]:
            d = PurchaseOrderDraft(
                draft_number=f"APO-{uuid.uuid4().hex[:6].upper()}",
                warehouse_id=item["warehouse_id"],
                product_id=item["product_id"],
                supplier_id=item.get("supplier_id"),
                quantity=item["optimized_qty"],
                unit_cost=item["unit_cost"],
                total_cost=item["estimated_cost"],
                status="pending_approval",
                source="autopilot",
                reason=f"[{cfg.objective}] {item['priority_reason']}",
            )
            db.add(d)
            db.flush()
            draft_ids.append(d.id)
            draft_summaries.append(f"{item['sku']} ×{item['optimized_qty']} (₹{item['estimated_cost']:,.0f})")
            total_cost += float(item["estimated_cost"])

        total_cost = round(total_cost, 2)
        app_req = ApprovalRequest(
            approval_type="purchase_order",
            title=f"Autopilot Plan: Order {len(draft_ids)} Priority SKU(s) (₹{total_cost:,.0f})",
            description=(
                f"Prepared under '{cfg.objective.replace('_', ' ')}' objective within ₹{effective_budget:,.0f} cycle cap: "
                + ", ".join(draft_summaries)
            ),
            status="pending",
            estimated_cost=total_cost,
            payload_json=json.dumps({"draft_ids": draft_ids}),
        )
        db.add(app_req)
        db.flush()

        dec = AutopilotDecision(
            decision_type="replenishment_plan",
            title=f"Prepared {len(draft_ids)} Purchase Order Draft(s) (₹{total_cost:,.0f})",
            explanation=(
                f"Prophet & LightGBM identified {len(at_risk_skus)} low/critical shelf position(s). "
                f"SciPy MILP selected the top {len(draft_ids)} items ({', '.join(draft_summaries[:3])}) "
                f"and deferred {len(plan['deferred_items'])} lower-urgency SKU(s) to obey your ₹{effective_budget:,.0f} cap."
            ),
            expected_consequence=(
                f"Protects ~₹{plan['expected_profit_protected']:,.0f} in expected contribution margin; "
                f"leaves ₹{max(0.0, avail_budget - total_cost):,.0f} of monthly budget available after commit."
            ),
            model_provenance=provenance_str,
            confidence_pct=conf_pct,
            estimated_cost=total_cost,
            status="prepared",
            approval_request_id=app_req.id,
            payload_json=json.dumps({"draft_ids": draft_ids, "deferred_count": len(plan["deferred_items"])}),
        )
        db.add(dec)
        decisions_created.append(dec)

    # 3. Same-SKU cross-warehouse stock transfer check
    if cfg.auto_stage_transfers:
        by_pid: dict[int, list[dict]] = {}
        for r in risks:
            if r.get("is_active"):
                by_pid.setdefault(r["product_id"], []).append(r)

        existing_pending_tr = (
            db.query(ApprovalRequest)
            .filter(ApprovalRequest.approval_type == "stock_transfer", ApprovalRequest.status == "pending")
            .first()
        )
        if existing_pending_tr is None:
            staged_tr_ids: list[int] = []
            tr_notes: list[str] = []
            for pid, slots in by_pid.items():
                if len(slots) < 2:
                    continue
                donors = [s for s in slots if s["rack_color"] == "blue" or s["current_available"] > max(60, s["min_stock_threshold"] * 2)]
                recips = [s for s in slots if s["rack_color"] in ("red", "yellow") and s["recommended_reorder_qty"] > 0]
                for dst in recips:
                    donor = next((d for d in donors if d["warehouse_id"] != dst["warehouse_id"] and d["current_available"] > 20), None)
                    if donor:
                        move_qty = min(
                            max(0, donor["current_available"] - max(donor["min_stock_threshold"], 25)),
                            dst["recommended_reorder_qty"],
                            max(10, donor["current_available"] // 3),
                        )
                        if move_qty >= 5:
                            tr = StockTransferRequest(
                                transfer_number=f"ATRF-{uuid.uuid4().hex[:6].upper()}",
                                from_warehouse_id=donor["warehouse_id"],
                                to_warehouse_id=dst["warehouse_id"],
                                product_id=pid,
                                quantity=int(move_qty),
                                status="pending_approval",
                                reason=f"Autopilot zero-spend rebalance for matching SKU {dst['sku']}",
                            )
                            db.add(tr)
                            db.flush()
                            staged_tr_ids.append(tr.id)
                            tr_notes.append(f"{dst['sku']}: {move_qty}u {donor['warehouse_code']}->{dst['warehouse_code']}")
            if staged_tr_ids:
                app_tr = ApprovalRequest(
                    approval_type="stock_transfer",
                    title=f"Autopilot Transfer: Rebalance {len(staged_tr_ids)} Same-SKU Lot(s) (₹0 Spend)",
                    description="; ".join(tr_notes),
                    status="pending",
                    estimated_cost=0.0,
                    payload_json=json.dumps({"transfer_ids": staged_tr_ids}),
                )
                db.add(app_tr)
                db.flush()
                dec_tr = AutopilotDecision(
                    decision_type="stock_transfer",
                    title=f"Proposed {len(staged_tr_ids)} Cash-Free Warehouse Transfer(s)",
                    explanation=f"Identical SKUs showed simultaneous excess and shortage across sites ({'; '.join(tr_notes)}).",
                    expected_consequence="Relieves shortage risk without consuming monthly purchasing budget.",
                    model_provenance=provenance_str,
                    confidence_pct=conf_pct,
                    estimated_cost=0.0,
                    status="prepared",
                    approval_request_id=app_tr.id,
                    payload_json=json.dumps({"transfer_ids": staged_tr_ids}),
                )
                db.add(dec_tr)
                decisions_created.append(dec_tr)

    # 4. Budget & Anomaly monitoring checks
    if fin["predictive"]["is_budget_insufficient"]:
        shortfall = float(fin["predictive"]["budget_shortfall"])
        dec_b = AutopilotDecision(
            decision_type="budget_warning",
            title=f"Predicted 30-Day Budget Shortfall of ₹{shortfall:,.0f}",
            explanation=(
                f"30-day predicted replenishment demand (₹{fin['predictive']['expected_30d_purchase_cost']:,.0f}) "
                f"exceeds available budget (₹{avail_budget:,.0f})."
            ),
            expected_consequence="Lower-margin items will be deferred automatically unless monthly budget is increased.",
            model_provenance="Prophet + SupplyFinance",
            confidence_pct=conf_pct,
            estimated_cost=shortfall,
            status="prepared",
        )
        db.add(dec_b)
        decisions_created.append(dec_b)

    anom_res = run_anomaly_detection(db)
    if anom_res["anomalies_flagged"] > 0:
        dec_a = AutopilotDecision(
            decision_type="anomaly_alert",
            title=f"Isolation Forest Flagged {anom_res['anomalies_flagged']} Operational Anomalies",
            explanation=", ".join(a["title"] for a in anom_res["alerts"][:3]),
            expected_consequence="Review alerted SKUs in Intelligence before releasing large manual POs.",
            model_provenance="Isolation Forest (live z-demand / movement / cost scan)",
            confidence_pct=conf_pct,
            estimated_cost=0.0,
            status="prepared",
        )
        db.add(dec_a)
        decisions_created.append(dec_a)

    cfg.last_run_at = utcnow()
    db.add(
        AuditLog(
            actor="supplyos_autopilot",
            action="autopilot_cycle",
            entity_type="autopilot_config",
            entity_id=str(cfg.id),
            summary=f"Autopilot ({trigger_source}) prepared {len(decisions_created)} decision(s) [{provenance_str}]",
        )
    )
    db.commit()
    return {
        "trigger_source": trigger_source,
        "decisions_created": len(decisions_created),
        "effective_budget": effective_budget,
        "at_risk_skus": len(at_risk_skus),
        "anomalies_flagged": anom_res["anomalies_flagged"],
        "model_provenance": provenance_str,
        "confidence_pct": conf_pct,
        "fallback_active": fallback_active,
    }


def get_autopilot_overview(db: Session) -> dict:
    cfg = get_or_create_autopilot_config(db)
    risks = predict_stockout_probabilities(db)
    provenance_str, conf_pct, fallback_active = _compute_provenance_and_confidence(db, risks)
    decisions = db.query(AutopilotDecision).order_by(AutopilotDecision.id.desc()).limit(20).all()

    return {
        "config": {
            "id": cfg.id,
            "enabled": cfg.enabled,
            "objective": cfg.objective,
            "max_cycle_budget": float(cfg.max_cycle_budget),
            "interval_minutes": cfg.interval_minutes,
            "auto_stage_po": cfg.auto_stage_po,
            "auto_stage_transfers": cfg.auto_stage_transfers,
            "require_approval": cfg.require_approval,
            "last_run_at": cfg.last_run_at,
        },
        "model_provenance": provenance_str,
        "confidence_pct": conf_pct,
        "fallback_active": fallback_active,
        "decisions": [
            {
                "id": d.id,
                "decision_type": d.decision_type,
                "title": d.title,
                "explanation": d.explanation,
                "expected_consequence": d.expected_consequence,
                "model_provenance": d.model_provenance,
                "confidence_pct": d.confidence_pct,
                "estimated_cost": float(d.estimated_cost),
                "status": d.status,
                "approval_request_id": d.approval_request_id,
                "created_at": d.created_at,
            }
            for d in decisions
        ],
    }
