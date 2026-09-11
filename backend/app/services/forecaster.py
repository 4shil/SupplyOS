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
