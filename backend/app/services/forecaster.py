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
