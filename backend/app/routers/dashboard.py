from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    AnomalyAlert,
    ApprovalRequest,
    AuditLog,
    DemandHistory,
    ForecastModelRun,
    ForecastPoint,
    InventoryRecord,
    Order,
    Product,
    PurchaseOrderDraft,
    StockMovement,
    TrainingJob,
    Warehouse,
    WorkflowExecution,
)
from app.services.autopilot_service import get_autopilot_overview
from app.services.finance_service import get_financial_overview
from app.services.forecaster import create_training_job, run_training_job_background
from app.services.gpu_forecaster import get_compute_hardware_status, run_gpu_training_job_background
from app.services.risk_engine import evaluate_inventory_risks, get_latest_trained_runs
from app.services.supply_brain import predict_stockout_probabilities

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/overview")
def get_dashboard_overview(
    background_tasks: BackgroundTasks,
    warehouse_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    wh_query = db.query(Warehouse)
    if warehouse_id is not None:
        wh_query = wh_query.filter(Warehouse.id == warehouse_id)
    warehouses = wh_query.all()

    total_capacity = sum(w.capacity_units for w in warehouses)
    inv_query = db.query(func.sum(InventoryRecord.quantity_on_hand)).filter(InventoryRecord.is_active == True)
    if warehouse_id is not None:
        inv_query = inv_query.filter(InventoryRecord.warehouse_id == warehouse_id)
    total_units = int(inv_query.scalar() or 0)
    utilization_pct = round((total_units / total_capacity) * 100.0, 1) if total_capacity > 0 else 0.0

    order_q = db.query(Order).filter(Order.status.in_(["pending", "confirmed", "in_transit"]))
    if warehouse_id is not None:
        order_q = order_q.filter(Order.warehouse_id == warehouse_id)
    active_orders = order_q.count()

    risks = predict_stockout_probabilities(db, evaluate_inventory_risks(db, warehouse_id=warehouse_id))
    fin = get_financial_overview(db, warehouse_id=warehouse_id)
    open_anomalies = db.query(AnomalyAlert).filter(AnomalyAlert.status == "open").order_by(AnomalyAlert.detected_at.desc()).limit(6).all()
    pending_approvals = db.query(ApprovalRequest).filter(ApprovalRequest.status == "pending").order_by(ApprovalRequest.id.desc()).limit(6).all()
    pending_drafts = db.query(PurchaseOrderDraft).filter(PurchaseOrderDraft.status == "pending_approval").order_by(PurchaseOrderDraft.id.desc()).limit(6).all()
    audit_timeline = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(12).all()
    recent_workflows = db.query(WorkflowExecution).order_by(WorkflowExecution.id.desc()).limit(5).all()
    shortages = [r for r in risks if r["severity"] in ("critical", "high")]
    critical_count = sum(1 for r in risks if r["severity"] == "critical")
    restocks = [r for r in risks if r["recommended_reorder_qty"] > 0]
    excess_count = sum(1 for r in risks if r["severity"] == "excess")

    # Recent stock movements
    mv_q = db.query(StockMovement).order_by(StockMovement.created_at.desc())
    if warehouse_id is not None:
        mv_q = mv_q.filter(StockMovement.warehouse_id == warehouse_id)
    recent_movements = [
        {
            "id": m.id,
            "warehouse_name": m.warehouse.name,
            "sku": m.product.sku,
            "product_name": m.product.name,
            "movement_type": m.movement_type,
            "quantity_delta": m.quantity_delta,
            "quantity_after": m.quantity_after,
            "reference": m.reference,
            "created_at": m.created_at,
        }
        for m in mv_q.limit(12).all()
    ]

    # Aggregate last 30 days actual demand + next 30 days cached Prophet forecast
    cutoff = date.today() - timedelta(days=30)
    hist_q = (
        db.query(DemandHistory.date, func.sum(DemandHistory.quantity))
        .filter(DemandHistory.date >= cutoff)
    )
    if warehouse_id is not None:
        hist_q = hist_q.filter(DemandHistory.warehouse_id == warehouse_id)
    hist_rows = hist_q.group_by(DemandHistory.date).order_by(DemandHistory.date.asc()).all()

    latest_runs = get_latest_trained_runs(db)
    wh_product_ids = {r["product_id"] for r in risks}
    run_ids = [
        run.id
        for pid, run in latest_runs.items()
        if pid in wh_product_ids and run.status == "trained"
    ]

    forecast_series = []
    if run_ids:
        f_rows = (
            db.query(
                ForecastPoint.date,
                func.sum(ForecastPoint.yhat),
                func.sum(ForecastPoint.yhat_lower),
                func.sum(ForecastPoint.yhat_upper),
                func.sum(ForecastPoint.baseline_yhat),
            )
            .filter(ForecastPoint.run_id.in_(run_ids), ForecastPoint.kind == "forecast")
            .group_by(ForecastPoint.date)
            .order_by(ForecastPoint.date.asc())
            .all()
        )
        forecast_series = [
            {
                "date": str(d),
                "yhat": round(float(yh or 0), 1),
                "yhat_lower": round(float(yl or 0), 1),
                "yhat_upper": round(float(yu or 0), 1),
                "baseline_yhat": round(float(by or 0), 1),
            }
            for d, yh, yl, yu, by in f_rows
        ]

    # Operational insights derived strictly from live database + cached ML outputs
    insights = []
    if critical_count > 0:
        top_crit = shortages[0]
        insights.append({
            "level": "critical",
            "title": f"{critical_count} SKU(s) face imminent stockout",
            "detail": (
                f"{top_crit['sku']} ({top_crit['product_name']}) at {top_crit['warehouse_code']} has "
                f"{top_crit['current_available']} available units (~{top_crit['coverage_days']}d coverage). "
                f"Recommended order: {top_crit['recommended_reorder_qty']} units."
            ),
        })
    if restocks:
        total_rec_units = sum(r["recommended_reorder_qty"] for r in restocks)
        insights.append({
            "level": "warning",
            "title": f"{len(restocks)} replenishment action(s) recommended",
            "detail": f"Total suggested restock volume across monitored racks is {total_rec_units:,} units based on lead time and safety stock.",
        })
    if excess_count > 0:
        insights.append({
            "level": "info",
            "title": f"{excess_count} rack(s) hold excess inventory",
            "detail": "Overstocked blue-coded racks exceed 85% bin capacity or 75 days of demand coverage; pause replenishment for those SKUs.",
        })
    trained_count = len(run_ids)

    # AI-first automatic forecast refresh: if products have >= 30 days of demand
    # and no trained model yet (or older than 24h), schedule a background refresh once.
    active_job = db.query(TrainingJob).filter(TrainingJob.status.in_(["queued", "running"])).first()
    if not active_job:
        stale_cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        demand_counts = dict(
            db.query(DemandHistory.product_id, func.count(DemandHistory.id))
            .group_by(DemandHistory.product_id)
            .all()
        )
        needs_refresh = []
        for pid, days in demand_counts.items():
            if days < settings.min_training_days:
                continue
            r = latest_runs.get(pid)
            if not r or (r.status == "trained" and r.trained_at.replace(tzinfo=timezone.utc) < stale_cutoff):
                needs_refresh.append(pid)
        if needs_refresh:
            job = create_training_job(db, needs_refresh)
            hw = get_compute_hardware_status()
            if hw.get("gpu_available"):
                background_tasks.add_task(run_gpu_training_job_background, job.id, needs_refresh)
            else:
                background_tasks.add_task(run_training_job_background, job.id, needs_refresh)

    # Plain-language actionable recommendations for ordinary warehouse staff
    actionable_recommendations = []
    for r in risks:
        if r["severity"] in ("critical", "high") or r["recommended_reorder_qty"] > 0 or r["rack_color"] == "blue" or r["trend_direction"] == "increasing":
            actionable_recommendations.append({
                "inventory_record_id": r["inventory_record_id"],
                "product_id": r["product_id"],
                "sku": r["sku"],
                "product_name": r["product_name"],
                "warehouse_id": r["warehouse_id"],
                "warehouse_name": r["warehouse_name"],
                "aisle": r["aisle"],
                "rack": r["rack"],
                "current_available": r["current_available"],
                "incoming_qty": r["incoming_qty"],
                "supplier_id": r["supplier_id"],
                "supplier_name": r["supplier_name"],
                "recommended_reorder_qty": r["recommended_reorder_qty"],
                "severity": r["severity"],
                "rack_color": r["rack_color"],
                "headline": r["plain_headline"],
                "explanation": r["plain_explanation"],
                "reason": r["recommendation_reason"],
                "action_type": r["action_type"],
            })

    upcoming_deliveries = [
        {
            "id": o.id,
            "order_number": o.order_number,
            "direction": o.direction,
            "warehouse_id": o.warehouse_id,
            "warehouse_name": o.warehouse.name if o.warehouse else "",
            "counterpart_name": o.counterpart_name,
            "destination_city": o.destination_city,
            "expected_date": str(o.expected_date),
            "status": o.status,
            "total_qty": o.shipment.total_cargo_qty if o.shipment else sum(i.quantity for i in o.items),
            "items_summary": ", ".join(f"{i.product.name} (×{i.quantity})" for i in o.items[:2]),
        }
        for o in order_q.order_by(Order.expected_date.asc()).limit(6).all()
    ]

    rack_health_counts = {
        "healthy": sum(1 for r in risks if r["rack_color"] == "green"),
        "low_soon": sum(1 for r in risks if r["rack_color"] == "yellow"),
        "running_out": sum(1 for r in risks if r["rack_color"] == "red"),
        "overstocked": sum(1 for r in risks if r["rack_color"] == "blue"),
        "inactive": sum(1 for r in risks if r["rack_color"] == "grey"),
    }

    is_demo = db.query(Product).filter(Product.is_demo == True).count() > 0
    if trained_count == 0:
        insights.append({
            "level": "info",
            "title": "Prophet ML models awaiting training",
            "detail": "Stockout projections currently use historical average heuristics. Visit Model Training Centre to train Prophet models.",
        })
    else:
        insights.append({
            "level": "success",
            "title": f"{trained_count} Prophet demand model(s) active",
            "detail": "Forecast-driven coverage and reorder quantities are powered by locally persisted Prophet models.",
        })

    return {
        "kpis": {
            "total_inventory_units": total_units,
            "total_capacity_units": total_capacity,
            "capacity_utilization_pct": utilization_pct,
            "active_orders_count": active_orders,
            "predicted_shortages_count": len(shortages),
            "critical_stockouts_count": critical_count,
            "recommended_replenishments_count": len(restocks),
            "trained_models_count": trained_count,
        },
        "shortage_alerts": shortages[:8],
        "recommended_replenishments": sorted(restocks, key=lambda r: r["recommended_reorder_qty"], reverse=True)[:8],
        "demand_history_30d": [{"date": str(d), "actual": int(q or 0)} for d, q in hist_rows],
        "demand_forecast_30d": forecast_series,
        "recent_activities": recent_movements,
        "operational_insights": insights,
        "actionable_recommendations": actionable_recommendations[:10],
        "upcoming_deliveries": upcoming_deliveries,
        "rack_health_counts": rack_health_counts,
        "auto_refresh_active": active_job is not None,
        "is_demo_dataset": is_demo,
        "finance_summary": fin,
        "open_anomalies": [
            {
                "id": a.id,
                "category": a.category,
                "severity": a.severity,
                "title": a.title,
                "explanation": a.explanation,
                "detected_at": a.detected_at,
            }
            for a in open_anomalies
        ],
        "pending_approvals": [
            {
                "id": a.id,
                "approval_type": a.approval_type,
                "title": a.title,
                "description": a.description,
                "estimated_cost": a.estimated_cost,
                "workflow_execution_id": a.workflow_execution_id,
                "created_at": a.created_at,
            }
            for a in pending_approvals
        ],
        "prepared_po_drafts_count": len(pending_drafts),
        "activity_timeline": [
            {
                "id": log.id,
                "actor": log.actor,
                "action": log.action,
                "summary": log.summary,
                "created_at": log.created_at,
            }
            for log in audit_timeline
        ],
        "recent_workflows": [
            {
                "id": w.id,
                "workflow_name": w.workflow.name if w.workflow else "",
                "status": w.status,
                "summary": w.summary,
                "started_at": w.started_at,
            }
            for w in recent_workflows
        ],
        "autopilot": get_autopilot_overview(db),
        "prepared_po_drafts": [
            {
                "id": d.id,
                "draft_number": d.draft_number,
                "sku": d.product.sku if d.product else "",
                "product_name": d.product.name if d.product else "",
                "warehouse_name": d.warehouse.name if d.warehouse else "",
                "quantity": d.quantity,
                "total_cost": float(d.total_cost),
                "reason": d.reason,
            }
            for d in pending_drafts
        ],
    }
