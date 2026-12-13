import json
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    AnomalyAlert,
    AnomalyModelRun,
    ApprovalRequest,
    AuditLog,
    BudgetPeriod,
    DemandHistory,
    FinancialTransaction,
    ForecastModelRun,
    InventoryRecord,
    Order,
    Product,
    PurchaseOrderDraft,
    RiskModelRun,
    Shipment,
    StockMovement,
    StockTransferRequest,
    Supplier,
    TrainingJob,
    Warehouse,
    Workflow,
    WorkflowExecution,
)
from app.seed import clear_all_tables, seed_demo_database
from app.services.finance_service import get_active_budget, get_financial_overview
from app.services.forecaster import create_training_job, run_training_job_background, train_product_model
from app.services.gpu_forecaster import get_compute_hardware_status, run_gpu_training_job_background
from app.services.optimizer_engine import optimize_purchasing_plan
from app.services.supply_brain import predict_stockout_probabilities, run_anomaly_detection, train_lightgbm_risk_model
from app.services.workflow_engine import decide_approval_request, ensure_prebuilt_workflows, execute_workflow

router = APIRouter(prefix="/api/system", tags=["System & Onboarding"])


class WarehouseCreateSimple(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    city: str = Field(..., min_length=2, max_length=80)
    country: str = Field(default="India", max_length=80)
    capacity_units: int = Field(default=5000, gt=0)


class ScenarioInput(BaseModel):
    scenario: Literal[
        "demand_surge",
        "price_increase",
        "shipment_delay",
        "budget_reduction",
        "inventory_discrepancy",
    ]
    magnitude_pct: float = Field(default=45.0, ge=5.0, le=300.0)
    budget_override: Optional[float] = Field(default=None, gt=0)
    product_id: Optional[int] = None


@router.get("/status")
def get_system_status(db: Session = Depends(get_db)):
    wh_count = db.query(Warehouse).count()
    prod_count = db.query(Product).count()
    demo_count = db.query(Product).filter(Product.is_demo == True).count()
    trained_count = db.query(func.count(func.distinct(ForecastModelRun.product_id))).filter(
        ForecastModelRun.status == "trained"
    ).scalar() or 0
    return {
        "initialized": wh_count > 0,
        "warehouse_count": wh_count,
        "product_count": prod_count,
        "is_demo_mode": demo_count > 0,
        "trained_models_count": int(trained_count),
        "hardware": get_compute_hardware_status(),
    }


@router.get("/diagnostics")
def get_system_diagnostics(db: Session = Depends(get_db)):
    hw = get_compute_hardware_status()
    db_file = Path(settings.database_url.replace("sqlite:///", ""))
    db_size_kb = round(db_file.stat().st_size / 1024.0, 1) if db_file.exists() else 0.0
    model_files = list(settings.models_dir.glob("*")) if settings.models_dir.exists() else []
    models_size_kb = round(sum(f.stat().st_size for f in model_files if f.is_file()) / 1024.0, 1)

    latest_run = db.query(ForecastModelRun).order_by(ForecastModelRun.trained_at.desc()).first()
    latest_risk = db.query(RiskModelRun).order_by(RiskModelRun.trained_at.desc()).first()
    latest_anom = db.query(AnomalyModelRun).order_by(AnomalyModelRun.trained_at.desc()).first()
    return {
        "status": "healthy",
        "hardware": hw,
        "database": {
            "path": str(db_file),
            "size_kb": db_size_kb,
            "warehouses": db.query(Warehouse).count(),
            "suppliers": db.query(Supplier).count(),
            "products": db.query(Product).count(),
            "inventory_slots": db.query(InventoryRecord).count(),
            "stock_movements": db.query(StockMovement).count(),
            "demand_history_rows": db.query(DemandHistory).count(),
            "orders": db.query(Order).count(),
            "model_runs": db.query(ForecastModelRun).count(),
            "workflows": db.query(Workflow).count(),
            "financial_transactions": db.query(FinancialTransaction).count(),
        },
        "artifacts": {
            "models_dir": str(settings.models_dir),
            "file_count": len(model_files),
            "total_size_kb": models_size_kb,
            "last_trained_at": latest_run.trained_at if latest_run else None,
            "last_model_type": latest_run.model_type if latest_run else None,
            "risk_model_f1": latest_risk.f1 if latest_risk else None,
            "anomaly_model_f1": latest_anom.f1 if latest_anom else None,
        },
        "active_jobs": db.query(TrainingJob).filter(TrainingJob.status.in_(["queued", "running"])).count(),
    }


@router.post("/onboarding/warehouse")
def onboarding_create_warehouse(payload: WarehouseCreateSimple, db: Session = Depends(get_db)):
    code = f"WH-{payload.city[:3].upper()}"
    idx = 1
    while db.query(Warehouse).filter(Warehouse.code == code).first():
        idx += 1
        code = f"WH-{payload.city[:2].upper()}{idx}"

    wh = Warehouse(
        code=code,
        name=payload.name.strip(),
        city=payload.city.strip(),
        country=payload.country.strip(),
        address=f"{payload.city.strip()}, {payload.country.strip()}",
        capacity_units=payload.capacity_units,
        dock_count=6,
    )
    db.add(wh)
    if db.query(Supplier).count() == 0:
        db.add(
            Supplier(
                code="SUP-LOCAL",
                name="Primary Local Supplier",
                country=payload.country.strip(),
                lead_time_days=5,
                reliability_score=95.0,
            )
        )
    db.commit()
    db.refresh(wh)
    return {"id": wh.id, "code": wh.code, "name": wh.name}


@router.post("/demo/load")
def load_demo_mode(background_tasks: BackgroundTasks, reset: bool = True, db: Session = Depends(get_db)):
    res = seed_demo_database(db, force_reset=reset)
    ensure_prebuilt_workflows(db)
    pids = [p.id for p in db.query(Product.id).all()]
    if pids:
        existing_trained = db.query(ForecastModelRun).filter(ForecastModelRun.status == "trained").count()
        if existing_trained == 0:
            job = create_training_job(db, pids)
            hw = get_compute_hardware_status()
            if hw.get("gpu_available"):
                background_tasks.add_task(run_gpu_training_job_background, job.id, pids)
            else:
                background_tasks.add_task(run_training_job_background, job.id, pids)
    return {"loaded": True, "seed": res}


@router.post("/fresh-start")
def reset_to_empty_store(db: Session = Depends(get_db)):
    clear_all_tables(db, keep_workflows=False)
    return {"cleared": True}


@router.post("/simulate")
def run_isolated_scenario_simulation(payload: ScenarioInput, db: Session = Depends(get_db)):
    """
    Isolated Scenario Simulator (never mutates actual operational inventory or ledger).
    Models how SupplyBrain, SupplyFinance, SupplyFlow, and 3D Warehouse respond to disruptions.
    """
    fin = get_financial_overview(db)
    risks = predict_stockout_probabilities(db)
    target_risk = (
        next((r for r in risks if r["product_id"] == payload.product_id), risks[0])
        if risks
        else None
    )
    if not target_risk:
        raise HTTPException(status_code=400, detail="No products available to simulate")

    base_budget = fin["budget"]["available_budget"]
    sim_budget = float(payload.budget_override) if payload.budget_override else base_budget
    mult = 1.0 + (payload.magnitude_pct / 100.0)

    sim_alerts = []
    affected_racks = []
    workflow_reaction = ""

    if payload.scenario == "demand_surge":
        new_daily = round(target_risk["avg_daily_forecast"] * mult, 1)
        new_cov = round(target_risk["current_available"] / max(0.1, new_daily), 1)
        new_color = "red" if new_cov <= target_risk["supplier_lead_time_days"] else "yellow"
        sim_alerts.append(f"Simulated +{payload.magnitude_pct:.0f}% demand spike on {target_risk['sku']}: coverage drops from {target_risk['coverage_days']}d to {new_cov}d.")
        affected_racks.append({"warehouse": target_risk["warehouse_code"], "rack": f"{target_risk['aisle']}{target_risk['rack']}", "from": target_risk["rack_color"], "to": new_color})
        workflow_reaction = "Intelligent Replenishment triggers MILP re-optimization and drafts urgent POs for manager approval."
    elif payload.scenario == "price_increase":
        sim_alerts.append(f"Simulated +{payload.magnitude_pct:.0f}% supplier unit cost increase: Isolation Forest flags price_anomaly alert.")
        sim_budget = max(5000.0, base_budget / mult)
        workflow_reaction = "Supplier Intelligence flags invoice variance; Budget Guardian checks margin compression."
    elif payload.scenario == "shipment_delay":
        extra_days = max(3, int(round(payload.magnitude_pct / 15.0)))
        new_cov = round(max(0.0, (target_risk["coverage_days"] or 7.0) - extra_days), 1)
        affected_racks.append({"warehouse": target_risk["warehouse_code"], "rack": f"{target_risk['aisle']}{target_risk['rack']}", "from": target_risk["rack_color"], "to": "red"})
        sim_alerts.append(f"Simulated +{extra_days}-day inbound delay: {target_risk['sku']} faces stockout window ({new_cov}d effective buffer).")
        workflow_reaction = "Overstock Prevention proposes emergency inter-warehouse transfer; manager confirmation required."
    elif payload.scenario == "budget_reduction":
        sim_budget = round(base_budget * max(0.15, 1.0 - payload.magnitude_pct / 100.0), 2)
        sim_alerts.append(f"Simulated budget reduction to ₹{sim_budget:,.0f}.")
        workflow_reaction = "Budget Guardian triggers shortfall warning and SciPy MILP defers lower-margin SKUs."
    elif payload.scenario == "inventory_discrepancy":
        sim_alerts.append(f"Simulated unexpected -{int(payload.magnitude_pct)} unit count discrepancy on {target_risk['sku']}: Isolation Forest flags discrepancy alert.")
        affected_racks.append({"warehouse": target_risk["warehouse_code"], "rack": f"{target_risk['aisle']}{target_risk['rack']}", "from": target_risk["rack_color"], "to": "red"})
        workflow_reaction = "Inventory Watchdog alerts manager to recount shelf before automated purchasing."

    sim_plan = optimize_purchasing_plan(db, budget_limit=sim_budget)
    return {
        "isolated_simulation": True,
        "scenario": payload.scenario,
        "simulated_budget": round(sim_budget, 2),
        "baseline_budget": round(base_budget, 2),
        "alerts": sim_alerts,
        "affected_racks": affected_racks,
        "workflow_reaction": workflow_reaction,
        "optimized_plan": {
            "recommended_count": len(sim_plan["recommended_items"]),
            "deferred_count": len(sim_plan["deferred_items"]),
            "total_recommended_cost": sim_plan["total_recommended_cost"],
            "remaining_budget": sim_plan["remaining_budget"],
            "top_items": sim_plan["recommended_items"][:5],
        },
    }


def _get_sandbox_db_path() -> Path:
    return settings.models_dir.parent / "demo_e2e_sandbox.db"


def _open_sandbox_session(source_db: Optional[Session] = None):
    import sqlite3
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.database import Base

    sandbox_path = _get_sandbox_db_path()
    if source_db is not None:
        if sandbox_path.exists():
            sandbox_path.unlink()
        bind = source_db.get_bind()
        raw_src = bind.raw_connection()
        try:
            dst_conn = sqlite3.connect(str(sandbox_path))
            drv = getattr(raw_src, "driver_connection", raw_src.connection)
            drv.backup(dst_conn)
            dst_conn.close()
        finally:
            raw_src.close()

    eng = create_engine(f"sqlite:///{sandbox_path.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    SL = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)
    return eng, SL()


@router.post("/demo/e2e-scenario")
def trigger_mandatory_e2e_scenario(db: Session = Depends(get_db)):
    """
    Isolated 11-step E2E demonstration (Steps 1–8) executed inside `demo_e2e_sandbox.db`
    so actual operational tables, inventory, orders, and budgets are never mutated.
    """
    ensure_prebuilt_workflows(db)
    db.commit()
    eng, sdb = _open_sandbox_session(source_db=db)
    try:
        prod = sdb.query(Product).filter(Product.sku == "ELEC-101").first() or sdb.query(Product).filter(Product.is_archived == False).first()
        if not prod:
            raise HTTPException(status_code=400, detail="Seed demo database first")
        rec = sdb.query(InventoryRecord).filter(InventoryRecord.product_id == prod.id).first()
        today = date.today()

        for d_off in range(5, 0, -1):
            d = today - timedelta(days=d_off)
            existing = sdb.query(DemandHistory).filter_by(product_id=prod.id, date=d).first()
            surge_qty = 48 + (5 - d_off) * 4
            if existing:
                existing.quantity = surge_qty
                existing.source = "e2e_surge"
            else:
                sdb.add(DemandHistory(warehouse_id=rec.warehouse_id, product_id=prod.id, date=d, quantity=surge_qty, source="e2e_surge"))
        if rec:
            rec.quantity_on_hand = min(rec.quantity_on_hand, 28)
        sdb.commit()

        forecast_run = train_product_model(sdb, prod.id)
        risk_run = train_lightgbm_risk_model(sdb)
        anomaly_res = run_anomaly_detection(sdb)

        fin_before = get_financial_overview(sdb)
        already_used = fin_before["budget"]["completed_expenditure"] + fin_before["budget"]["committed_expenditure"]
        budget = get_active_budget(sdb)
        budget.total_budget = round(already_used + 25000.0, 2)
        sdb.commit()
        fin = get_financial_overview(sdb)

        wf = sdb.query(Workflow).filter(Workflow.slug == "intelligent-replenishment").first()
        execution = execute_workflow(sdb, wf.id, trigger_source="e2e_demand_surge")

        pending_approval = (
            sdb.query(ApprovalRequest)
            .filter(ApprovalRequest.workflow_execution_id == execution.id, ApprovalRequest.status == "pending")
            .order_by(ApprovalRequest.id.desc())
            .first()
        )
        all_risks = predict_stockout_probabilities(sdb)
        affected_racks = [
            {"warehouse": r["warehouse_code"], "rack": f"{r['aisle']}{r['rack']}", "color": r["rack_color"], "sku": r["sku"]}
            for r in all_risks
            if r["rack_color"] in ("red", "yellow")
        ][:6]

        return {
            "scenario": "mandatory_11_step_e2e",
            "isolated_sandbox": True,
            "steps_completed": 8,
            "awaiting_manager_approval": pending_approval is not None,
            "approval_request_id": pending_approval.id if pending_approval else None,
            "approval_title": pending_approval.title if pending_approval else None,
            "workflow_execution_id": execution.id,
            "workflow_status": execution.status,
            "product_sku": prod.sku,
            "forecast_30d_status": forecast_run.status,
            "risk_model_f1": risk_run.f1,
            "anomalies_flagged": anomaly_res["anomalies_flagged"],
            "affected_racks": affected_racks,
            "available_budget": fin["budget"]["available_budget"],
            "unconstrained_needed": fin["predictive"]["expected_30d_purchase_cost"],
            "budget_shortfall": fin["predictive"]["budget_shortfall"],
            "next_step": "Click Approve Sandbox Plan below to finalize Steps 9–11 inside the isolated demo sandbox without modifying operational records.",
        }
    finally:
        sdb.close()
        eng.dispose()


@router.post("/demo/e2e-scenario/approve")
def approve_mandatory_e2e_scenario(approval_id: Optional[int] = None):
    """Execute Steps 9–11 of the E2E demo strictly inside the isolated demo sandbox."""
    if not _get_sandbox_db_path().exists():
        raise HTTPException(status_code=400, detail="Run Steps 1–8 first to initialize the E2E demo sandbox")
    eng, sdb = _open_sandbox_session(source_db=None)
    try:
        req = (
            sdb.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
            if approval_id is not None
            else sdb.query(ApprovalRequest).filter(ApprovalRequest.status == "pending").order_by(ApprovalRequest.id.desc()).first()
        )
        if not req:
            raise HTTPException(status_code=404, detail="No pending sandbox approval request found")
        orders_before = sdb.query(Order).count()
        decided = decide_approval_request(sdb, req.id, approve=True)
        orders_after = sdb.query(Order).count()
        fin_after = get_financial_overview(sdb)
        ex = (
            sdb.query(WorkflowExecution).filter(WorkflowExecution.id == req.workflow_execution_id).first()
            if req.workflow_execution_id
            else None
        )
        return {
            "isolated_sandbox": True,
            "steps_completed": 11,
            "approval_status": decided.status,
            "orders_created": orders_after - orders_before,
            "remaining_sandbox_budget": fin_after["budget"]["available_budget"],
            "workflow_status": ex.status if ex else "completed",
            "workflow_summary": ex.summary if ex else decided.title,
        }
    finally:
        sdb.close()
        eng.dispose()
