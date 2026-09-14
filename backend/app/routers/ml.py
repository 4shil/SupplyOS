import csv
import io
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AnomalyAlert, AnomalyModelRun, DemandHistory, ForecastModelRun, InventorySnapshot, Product, RiskModelRun, TrainingJob, Warehouse
from app.services.forecaster import (
    create_training_job,
    run_training_job_background,
    serialize_product_forecast,
)
from app.services.gpu_forecaster import (
    get_compute_hardware_status,
    run_gpu_training_job_background,
)
from app.services.optimizer_engine import optimize_purchasing_plan, run_strategy_backtest
from app.services.risk_engine import evaluate_inventory_risks, get_latest_trained_runs
from app.services.supply_brain import (
    get_forecast_model_winners,
    predict_stockout_probabilities,
    run_anomaly_detection,
    train_lightgbm_risk_model,
)

router = APIRouter(prefix="/api/ml", tags=["Machine Learning"])


class TrainRequest(BaseModel):
    product_ids: Optional[list[int]] = None
    model_type: str = "prophet"  # "prophet" | "pytorch_gpu"


@router.get("/overview")
def get_ml_overview(db: Session = Depends(get_db)):
    products = db.query(Product).order_by(Product.sku.asc()).all()
    latest_runs = get_latest_trained_runs(db)

    total_demand_rows = db.query(func.count(DemandHistory.id)).scalar() or 0
    date_bounds = db.query(func.min(DemandHistory.date), func.max(DemandHistory.date)).first()
    demand_counts = dict(
        db.query(DemandHistory.product_id, func.count(DemandHistory.id))
        .group_by(DemandHistory.product_id)
        .all()
    )

    trained_runs = [r for r in latest_runs.values() if r.status == "trained"]
    insufficient_runs = [r for r in latest_runs.values() if r.status == "insufficient_data"]

    avg_mae = round(sum(r.mae for r in trained_runs if r.mae is not None) / len(trained_runs), 2) if trained_runs else None
    avg_rmse = round(sum(r.rmse for r in trained_runs if r.rmse is not None) / len(trained_runs), 2) if trained_runs else None
    avg_wape = round(sum(r.wape for r in trained_runs if r.wape is not None) / len(trained_runs), 2) if trained_runs else None
    avg_b_mae = round(sum(r.baseline_mae for r in trained_runs if r.baseline_mae is not None) / len(trained_runs), 2) if trained_runs else None
    avg_b_rmse = round(sum(r.baseline_rmse for r in trained_runs if r.baseline_rmse is not None) / len(trained_runs), 2) if trained_runs else None
    avg_b_wape = round(sum(r.baseline_wape for r in trained_runs if r.baseline_wape is not None) / len(trained_runs), 2) if trained_runs else None

    product_summaries = []
    for p in products:
        run = latest_runs.get(p.id)
        product_summaries.append({
            "product_id": p.id,
            "sku": p.sku,
            "name": p.name,
            "category": p.category,
            "history_days": int(demand_counts.get(p.id, 0)),
            "model_type": run.model_type if run else "prophet",
            "model_status": run.status if run else "untrained",
            "mae": run.mae if run else None,
            "rmse": run.rmse if run else None,
            "wape": run.wape if run else None,
            "baseline_wape": run.baseline_wape if run else None,
            "trend_direction": run.trend_direction if run else "unknown",
            "trained_at": run.trained_at if run else None,
            "warning_message": run.warning_message if run else None,
        })

    recent_jobs = db.query(TrainingJob).order_by(TrainingJob.started_at.desc()).limit(5).all()
    source_rows = db.query(DemandHistory.source, func.count(DemandHistory.id)).group_by(DemandHistory.source).all()
    snap_rows = db.query(InventorySnapshot.source, func.count(InventorySnapshot.id)).group_by(InventorySnapshot.source).all()

    return {
        "hardware": get_compute_hardware_status(),
        "dataset": {
            "total_demand_rows": int(total_demand_rows),
            "start_date": str(date_bounds[0]) if date_bounds and date_bounds[0] else None,
            "end_date": str(date_bounds[1]) if date_bounds and date_bounds[1] else None,
            "total_products": len(products),
            "demand_sources": {src: int(cnt) for src, cnt in source_rows},
            "snapshot_sources": {src: int(cnt) for src, cnt in snap_rows},
        },
        "summary": {
            "trained_count": len(trained_runs),
            "insufficient_count": len(insufficient_runs),
            "untrained_count": max(0, len(products) - len(latest_runs)),
            "avg_prophet_mae": avg_mae,
            "avg_prophet_rmse": avg_rmse,
            "avg_prophet_wape": avg_wape,
            "avg_baseline_mae": avg_b_mae,
            "avg_baseline_rmse": avg_b_rmse,
            "avg_baseline_wape": avg_b_wape,
        },
        "products": product_summaries,
        "recent_jobs": [
            {
                "id": j.id,
                "status": j.status,
                "total_products": j.total_products,
                "completed_products": j.completed_products,
                "failed_products": j.failed_products,
                "message": j.message,
                "started_at": j.started_at,
                "finished_at": j.finished_at,
            }
            for j in recent_jobs
        ],
    }


@router.post("/train")
def trigger_training(req: TrainRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    if req.product_ids:
        product_ids = [
            p.id for p in db.query(Product.id).filter(Product.id.in_(req.product_ids)).all()
        ]
    else:
        product_ids = [p.id for p in db.query(Product.id).order_by(Product.id.asc()).all()]

    if not product_ids:
        raise HTTPException(status_code=400, detail="No products found to train")

    job = create_training_job(db, product_ids)
    if req.model_type == "pytorch_gpu":
        background_tasks.add_task(run_gpu_training_job_background, job.id, product_ids)
    else:
        background_tasks.add_task(run_training_job_background, job.id, product_ids)
    return {
        "job_id": job.id,
        "status": job.status,
        "model_type": req.model_type,
        "total_products": job.total_products,
        "message": job.message,
    }


@router.get("/jobs/{job_id}")
def get_training_job(job_id: str, db: Session = Depends(get_db)):
    job = db.query(TrainingJob).filter(TrainingJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Training job not found")
    return {
        "id": job.id,
        "status": job.status,
        "total_products": job.total_products,
        "completed_products": job.completed_products,
        "failed_products": job.failed_products,
        "message": job.message,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
    }


@router.get("/products/{product_id}/forecast")
def get_product_forecast(product_id: int, db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    run = (
        db.query(ForecastModelRun)
        .filter(ForecastModelRun.product_id == product_id)
        .order_by(ForecastModelRun.trained_at.desc(), ForecastModelRun.id.desc())
        .first()
    )
    return serialize_product_forecast(db, product, run)


@router.get("/products/{product_id}/history")
def get_product_model_history(product_id: int, db: Session = Depends(get_db)):
    runs = (
        db.query(ForecastModelRun)
        .filter(ForecastModelRun.product_id == product_id)
        .order_by(ForecastModelRun.trained_at.desc(), ForecastModelRun.id.desc())
        .limit(15)
        .all()
    )
    return [
        {
            "id": r.id,
            "model_type": r.model_type,
            "status": r.status,
            "train_rows": r.train_rows,
            "test_rows": r.test_rows,
            "mae": r.mae,
            "rmse": r.rmse,
            "wape": r.wape,
            "baseline_mae": r.baseline_mae,
            "baseline_rmse": r.baseline_rmse,
            "baseline_wape": r.baseline_wape,
            "trend_direction": r.trend_direction,
            "trained_at": r.trained_at,
            "warning_message": r.warning_message,
        }
        for r in runs
    ]


@router.get("/risks")
def get_stock_risks(warehouse_id: Optional[int] = Query(default=None), db: Session = Depends(get_db)):
    risks = evaluate_inventory_risks(db, warehouse_id=warehouse_id)
    return predict_stockout_probabilities(db, risks)


@router.get("/forecast-winners")
def forecast_winners(db: Session = Depends(get_db)):
    return get_forecast_model_winners(db)


@router.post("/risk/train")
def train_risk_classifier(db: Session = Depends(get_db)):
    run = train_lightgbm_risk_model(db)
    import json
    return {
        "id": run.id,
        "model_type": run.model_type,
        "status": run.status,
        "train_rows": run.train_rows,
        "test_rows": run.test_rows,
        "precision": run.precision,
        "recall": run.recall,
        "f1": run.f1,
        "pr_auc": run.pr_auc,
        "feature_importances": json.loads(run.feature_importances_json or "{}"),
        "warning_message": run.warning_message,
        "trained_at": run.trained_at,
    }


@router.get("/risk/summary")
def get_risk_model_summary(db: Session = Depends(get_db)):
    import json
    run = db.query(RiskModelRun).order_by(RiskModelRun.id.desc()).first()
    return {
        "latest_run": (
            {
                "id": run.id,
                "model_type": run.model_type,
                "status": run.status,
                "train_rows": run.train_rows,
                "test_rows": run.test_rows,
                "precision": run.precision,
                "recall": run.recall,
                "f1": run.f1,
                "pr_auc": run.pr_auc,
                "feature_importances": json.loads(run.feature_importances_json or "{}"),
                "warning_message": run.warning_message,
                "trained_at": run.trained_at,
            }
            if run
            else None
        )
    }


@router.post("/anomalies/scan")
def scan_anomalies(db: Session = Depends(get_db)):
    return run_anomaly_detection(db)


@router.get("/anomalies")
def list_anomalies(status: Optional[str] = Query(default="open"), db: Session = Depends(get_db)):
    q = db.query(AnomalyAlert).order_by(AnomalyAlert.detected_at.desc())
    if status and status != "all":
        q = q.filter(AnomalyAlert.status == status)
    latest_run = db.query(AnomalyModelRun).order_by(AnomalyModelRun.id.desc()).first()
    return {
        "benchmark": (
            {
                "label": "Synthetic Gaussian Calibration Check (Not Production Ground Truth)",
                "samples_evaluated": latest_run.samples_evaluated,
                "anomalies_flagged": latest_run.anomalies_flagged,
                "precision": latest_run.precision,
                "recall": latest_run.recall,
                "f1": latest_run.f1,
                "trained_at": latest_run.trained_at,
            }
            if latest_run
            else None
        ),
        "alerts": [
            {
                "id": a.id,
                "category": a.category,
                "severity": a.severity,
                "warehouse_id": a.warehouse_id,
                "product_id": a.product_id,
                "anomaly_score": a.anomaly_score,
                "title": a.title,
                "explanation": a.explanation,
                "status": a.status,
                "is_simulated": a.is_simulated,
                "detected_at": a.detected_at,
            }
            for a in q.limit(50).all()
        ],
    }


@router.post("/anomalies/{alert_id}/resolve")
def resolve_anomaly(alert_id: int, status: str = Query(default="reviewed"), db: Session = Depends(get_db)):
    alert = db.query(AnomalyAlert).filter(AnomalyAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Anomaly alert not found")
    alert.status = status if status in ("reviewed", "dismissed", "open") else "reviewed"
    db.commit()
    return {"id": alert.id, "status": alert.status}


@router.get("/optimize")
def run_budget_optimization(
    budget_limit: Optional[float] = Query(default=None),
    warehouse_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    return optimize_purchasing_plan(db, budget_limit=budget_limit, warehouse_id=warehouse_id)


@router.get("/strategy-comparison")
def compare_purchasing_strategies(
    days: int = Query(default=60, ge=30, le=180),
    cycle_budget: float = Query(default=55000.0, gt=0, le=5_000_000.0),
    db: Session = Depends(get_db),
):
    return run_strategy_backtest(db, days=days, cycle_budget=cycle_budget)


@router.post("/demand/import.csv")
async def import_demand_csv(file: UploadFile = File(...), replace_existing: bool = Query(default=False), db: Session = Depends(get_db)):
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise ValueError("Empty CSV file")
        required = {"sku", "date", "quantity"}
        missing = required - set(f.strip() for f in reader.fieldnames)
        if missing:
            raise ValueError(f"Missing required CSV columns: {', '.join(sorted(missing))}")

        products_by_sku = {p.sku.upper(): p for p in db.query(Product).all()}
        warehouses_by_code = {w.code.upper(): w for w in db.query(Warehouse).all()}
        default_wh = next(iter(warehouses_by_code.values()), None)
        if not default_wh:
            raise ValueError("No warehouses initialized")

        rows_to_add = []
        affected_product_ids = set()
        for row in reader:
            sku = (row.get("sku") or "").strip().upper()
            prod = products_by_sku.get(sku)
            if not prod:
                continue
            dt = datetime.strptime((row.get("date") or "").strip(), "%Y-%m-%d").date()
            qty = max(0, int(float(row.get("quantity") or 0)))
            wh_code = (row.get("warehouse_code") or "").strip().upper()
            wh = warehouses_by_code.get(wh_code, default_wh)
            affected_product_ids.add(prod.id)
            rows_to_add.append(
                DemandHistory(
                    warehouse_id=wh.id,
                    product_id=prod.id,
                    date=dt,
                    quantity=qty,
                    source="csv_import",
                )
            )

        if not rows_to_add:
            raise ValueError("No matching product SKUs found in uploaded demand CSV")

        if replace_existing and affected_product_ids:
            db.query(DemandHistory).filter(DemandHistory.product_id.in_(affected_product_ids)).delete(synchronize_session=False)

        db.bulk_save_objects(rows_to_add)
        db.commit()
        return {"imported_rows": len(rows_to_add), "products_updated": len(affected_product_ids)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to import demand CSV: {exc}")
