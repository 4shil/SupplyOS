import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Optional
import uuid

import joblib
import numpy as np
import pandas as pd
from prophet import Prophet
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import DemandHistory, ForecastModelRun, ForecastPoint, Product, TrainingJob, utcnow

logger = logging.getLogger(__name__)


def compute_wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = float(np.sum(np.abs(y_true)))
    if denom <= 1e-9:
        return 0.0
    return float(np.sum(np.abs(y_true - y_pred)) / denom * 100.0)


def _moving_average_forecast(train_df: pd.DataFrame, horizon_dates: pd.DatetimeIndex, window: int = 7) -> np.ndarray:
    """
    Lightweight day-of-week-aware moving-average baseline.
    Uses recent window mean blended with same-weekday historical mean from training split only.
    """
    recent = train_df.tail(window)["y"].mean()
    dow_means = train_df.groupby(train_df["ds"].dt.day_of_week)["y"].mean().to_dict()
    overall_mean = float(train_df["y"].mean()) if len(train_df) else 0.0
    preds = []
    for dt in horizon_dates:
        dow_val = dow_means.get(dt.day_of_week, overall_mean)
        val = 0.6 * float(recent) + 0.4 * float(dow_val)
        preds.append(max(0.0, val))
    return np.array(preds, dtype=float)


def _fit_prophet(df: pd.DataFrame) -> Prophet:
    span_days = (df["ds"].max() - df["ds"].min()).days if len(df) > 1 else 0
    model = Prophet(
        seasonality_mode="additive",
        yearly_seasonality=span_days >= 730,
        weekly_seasonality=span_days >= 14,
        daily_seasonality=False,
        interval_width=0.80,
        changepoint_prior_scale=0.05,
    )
    if 300 <= span_days < 730:
        # Low-order annual harmonic avoids Fourier boundary overfitting on 12-month series
        model.add_seasonality(name="yearly", period=365.25, fourier_order=2)
    model.fit(df[["ds", "y"]])
    return model


def train_product_model(db: Session, product_id: int) -> ForecastModelRun:
    """
    Train Prophet and moving-average baseline for a single product using
    chronological train-test splitting (no data leakage), evaluate MAE/RMSE/WAPE,
    persist the full-history Prophet artifact locally, and store cached forecast points.
    """
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise ValueError(f"Product {product_id} not found")

    rows = (
        db.query(DemandHistory.date, DemandHistory.quantity)
        .filter(DemandHistory.product_id == product_id)
        .order_by(DemandHistory.date.asc())
        .all()
    )

    if not rows:
        run = ForecastModelRun(
            product_id=product_id,
            model_type="prophet",
            status="insufficient_data",
            train_rows=0,
            test_rows=0,
            warning_message="No historical demand records found for this product. Import demand CSV or seed demo data first.",
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        return run

    raw_df = pd.DataFrame([{"ds": pd.Timestamp(r[0]), "y": float(r[1])} for r in rows])
    # Aggregate by date across warehouses if product appears in multiple rows per day
    df = raw_df.groupby("ds", as_index=False)["y"].sum().sort_values("ds").reset_index(drop=True)

    if len(df) < settings.min_training_days:
        run = ForecastModelRun(
            product_id=product_id,
            model_type="prophet",
            status="insufficient_data",
            train_rows=len(df),
            test_rows=0,
            train_start_date=df["ds"].min().date(),
            train_end_date=df["ds"].max().date(),
            warning_message=(
                f"Only {len(df)} days of historical demand available; at least {settings.min_training_days} days "
                "are required for reliable chronological Prophet training and evaluation."
            ),
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        return run

    # Chronological split: hold out last ~20% (clamped 7..30 days)
    test_size = min(30, max(7, len(df) // 5))
    train_df = df.iloc[:-test_size].copy()
    test_df = df.iloc[-test_size:].copy()

    try:
        # 1. Fit on training split only & evaluate on chronological test split
        eval_model = _fit_prophet(train_df)
        test_future = test_df[["ds"]].copy()
        eval_pred_df = eval_model.predict(test_future)

        y_true = test_df["y"].to_numpy(dtype=float)
        y_pred = np.clip(eval_pred_df["yhat"].to_numpy(dtype=float), 0.0, None)
        y_lower = np.clip(eval_pred_df["yhat_lower"].to_numpy(dtype=float), 0.0, None)
        y_upper = np.clip(eval_pred_df["yhat_upper"].to_numpy(dtype=float), 0.0, None)

        baseline_test_pred = _moving_average_forecast(train_df, pd.DatetimeIndex(test_df["ds"]))

        mae = float(mean_absolute_error(y_true, y_pred))
        rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
        wape = compute_wape(y_true, y_pred)

        b_mae = float(mean_absolute_error(y_true, baseline_test_pred))
        b_rmse = float(np.sqrt(mean_squared_error(y_true, baseline_test_pred)))
        b_wape = compute_wape(y_true, baseline_test_pred)

        # 2. Fit final model on full historical series & generate 30-day forward forecast
        full_model = _fit_prophet(df)
        last_date = df["ds"].max()
        future_dates = pd.date_range(start=last_date + pd.Timedelta(days=1), periods=settings.forecast_horizon_days, freq="D")
        future_df = pd.DataFrame({"ds": future_dates})
        forecast_df = full_model.predict(future_df)
        baseline_future = _moving_average_forecast(df, future_dates)

        # Trend analysis from Prophet trend component across last 30 historical + 30 future days
        trend_vals = forecast_df["trend"].to_numpy(dtype=float)
        slope = float((trend_vals[-1] - trend_vals[0]) / max(1, len(trend_vals) - 1))
        avg_level = max(1.0, float(df["y"].tail(30).mean()))
        rel_slope = slope / avg_level
        if rel_slope > 0.003:
            trend_dir = "increasing"
        elif rel_slope < -0.003:
            trend_dir = "decreasing"
        else:
            trend_dir = "stable"

        artifact_path = settings.models_dir / f"prophet_product_{product_id}.joblib"
        joblib.dump(
            {
                "product_id": product_id,
                "sku": product.sku,
                "model": full_model,
                "last_history_date": last_date.date().isoformat(),
                "trained_at": utcnow().isoformat(),
            },
            artifact_path,
            compress=3,
        )

        run = ForecastModelRun(
            product_id=product_id,
            model_type="prophet",
            status="trained",
            train_rows=len(train_df),
            test_rows=len(test_df),
            train_start_date=train_df["ds"].min().date(),
            train_end_date=train_df["ds"].max().date(),
            test_start_date=test_df["ds"].min().date(),
            test_end_date=test_df["ds"].max().date(),
            mae=round(mae, 3),
            rmse=round(rmse, 3),
            wape=round(wape, 2),
            baseline_mae=round(b_mae, 3),
            baseline_rmse=round(b_rmse, 3),
            baseline_wape=round(b_wape, 2),
            trend_direction=trend_dir,
            trend_slope=round(slope, 4),
            artifact_path=str(artifact_path),
            warning_message=None,
        )
        db.add(run)
        db.flush()

        point_rows: list[ForecastPoint] = []
        for idx in range(len(test_df)):
            point_rows.append(
                ForecastPoint(
                    run_id=run.id,
                    product_id=product_id,
                    date=test_df.iloc[idx]["ds"].date(),
                    kind="test_eval",
                    actual=round(float(y_true[idx]), 2),
                    yhat=round(float(y_pred[idx]), 2),
                    yhat_lower=round(float(y_lower[idx]), 2),
                    yhat_upper=round(float(y_upper[idx]), 2),
                    baseline_yhat=round(float(baseline_test_pred[idx]), 2),
                )
            )

        for idx in range(len(forecast_df)):
            point_rows.append(
                ForecastPoint(
                    run_id=run.id,
                    product_id=product_id,
                    date=forecast_df.iloc[idx]["ds"].date(),
                    kind="forecast",
                    actual=None,
                    yhat=round(float(max(0.0, forecast_df.iloc[idx]["yhat"])), 2),
                    yhat_lower=round(float(max(0.0, forecast_df.iloc[idx]["yhat_lower"])), 2),
                    yhat_upper=round(float(max(0.0, forecast_df.iloc[idx]["yhat_upper"])), 2),
                    baseline_yhat=round(float(baseline_future[idx]), 2),
                )
            )

        db.add_all(point_rows)
        db.commit()
        db.refresh(run)
        return run

    except Exception as exc:
        logger.exception("Prophet training failed for product %s", product_id)
        db.rollback()
        run = ForecastModelRun(
            product_id=product_id,
            model_type="prophet",
            status="failed",
            train_rows=len(train_df),
            test_rows=len(test_df),
            warning_message=f"Model training failed: {exc}",
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        return run


def create_training_job(db: Session, product_ids: list[int]) -> TrainingJob:
    job = TrainingJob(
        id=f"job-{uuid.uuid4().hex[:10]}",
        status="queued",
        total_products=len(product_ids),
        completed_products=0,
        failed_products=0,
        message=f"Queued training for {len(product_ids)} product(s).",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def run_training_job_background(job_id: str, product_ids: list[int]) -> None:
    """Background worker that trains Prophet models sequentially on CPU without blocking the API."""
    db = SessionLocal()
    try:
        job = db.query(TrainingJob).filter(TrainingJob.id == job_id).first()
        if not job:
            return
        job.status = "running"
        job.message = f"Training {len(product_ids)} Prophet forecasting model(s)..."
        db.commit()

        completed = 0
        failed = 0
        for pid in product_ids:
            run = train_product_model(db, pid)
            completed += 1
            if run.status == "failed":
                failed += 1
            job = db.query(TrainingJob).filter(TrainingJob.id == job_id).first()
            if job:
                job.completed_products = completed
                job.failed_products = failed
                job.message = f"Processed {completed}/{len(product_ids)} products."
                db.commit()

        job = db.query(TrainingJob).filter(TrainingJob.id == job_id).first()
        if job:
            job.status = "completed"
            job.finished_at = utcnow()
            job.message = f"Completed {completed} product(s) ({failed} failed)."
            db.commit()
    except Exception as exc:
        logger.exception("Background training job %s failed", job_id)
        job = db.query(TrainingJob).filter(TrainingJob.id == job_id).first()
        if job:
            job.status = "failed"
            job.finished_at = utcnow()
            job.message = f"Job failed: {exc}"
            db.commit()
    finally:
        db.close()


def serialize_product_forecast(db: Session, product: Product, run: Optional[ForecastModelRun]) -> dict:
    if not run:
        return {
            "product_id": product.id,
            "sku": product.sku,
            "product_name": product.name,
            "category": product.category,
            "model_status": "untrained",
            "model_type": "prophet",
            "trained_at": None,
            "train_rows": 0,
            "test_rows": 0,
            "mae": None,
            "rmse": None,
            "wape": None,
            "baseline_mae": None,
            "baseline_rmse": None,
            "baseline_wape": None,
            "trend_direction": "unknown",
            "trend_slope": 0.0,
            "forecast_7d_total": 0.0,
            "forecast_30d_total": 0.0,
            "baseline_7d_total": 0.0,
            "baseline_30d_total": 0.0,
            "warning_message": "Model has not been trained yet. Train this product in the Model Training Centre.",
            "points": [],
        }

    pts = (
        db.query(ForecastPoint)
        .filter(ForecastPoint.run_id == run.id)
        .order_by(ForecastPoint.date.asc())
        .all()
    )
    future_pts = [p for p in pts if p.kind == "forecast"]
    f7 = round(sum(p.yhat for p in future_pts[:7]), 1)
    f30 = round(sum(p.yhat for p in future_pts[:30]), 1)
    b7 = round(sum((p.baseline_yhat or 0.0) for p in future_pts[:7]), 1)
    b30 = round(sum((p.baseline_yhat or 0.0) for p in future_pts[:30]), 1)

    return {
        "product_id": product.id,
        "sku": product.sku,
        "product_name": product.name,
        "category": product.category,
        "model_status": run.status,
        "model_type": run.model_type,
        "trained_at": run.trained_at,
        "train_rows": run.train_rows,
        "test_rows": run.test_rows,
        "mae": run.mae,
        "rmse": run.rmse,
        "wape": run.wape,
        "baseline_mae": run.baseline_mae,
        "baseline_rmse": run.baseline_rmse,
        "baseline_wape": run.baseline_wape,
        "trend_direction": run.trend_direction,
        "trend_slope": run.trend_slope,
        "forecast_7d_total": f7,
        "forecast_30d_total": f30,
        "baseline_7d_total": b7,
        "baseline_30d_total": b30,
        "warning_message": run.warning_message,
        "points": [
            {
                "date": p.date,
                "kind": p.kind,
                "actual": p.actual,
                "yhat": p.yhat,
                "yhat_lower": p.yhat_lower,
                "yhat_upper": p.yhat_upper,
                "baseline_yhat": p.baseline_yhat,
            }
            for p in pts
        ],
    }
