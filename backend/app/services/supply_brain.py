import json
from datetime import date, timedelta
from typing import Optional

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AnomalyAlert,
    AnomalyModelRun,
    AuditLog,
    DemandHistory,
    FinancialTransaction,
    InventoryRecord,
    InventorySnapshot,
    Product,
    RiskModelRun,
    StockMovement,
    SupplierLeadTimeRecord,
)
from app.services.risk_engine import evaluate_inventory_risks, get_latest_trained_runs

RISK_MODEL_PATH = settings.models_dir / "lightgbm_risk_classifier.joblib"
ANOMALY_MODEL_PATH = settings.models_dir / "isolation_forest_anomaly.joblib"

RISK_FEATURES = [
    "stock_to_7d_ratio",
    "sales_velocity_7d",
    "forecast_velocity_7d",
    "lead_time_days",
    "incoming_ratio",
    "dow",
    "turnover_ratio",
    "historical_spike_rate",
]


def extract_stockout_risk_features(
    *,
    available_qty: float,
    incoming_qty: float,
    sales_velocity_7d: float,
    forecast_velocity_7d: float,
    lead_time_days: float,
    dow: float,
    historical_demand_arr: np.ndarray,
) -> dict[str, float]:
    """
    Shared deterministic feature extractor used identically during LightGBM training,
    rolling backtesting, and live inference (zero train-serve skew).
    """
    vel7 = max(0.25, float(sales_velocity_7d))
    f_vel7 = max(0.25, float(forecast_velocity_7d))
    lt = max(1.0, float(lead_time_days))
    avail = max(0.0, float(available_qty))
    inc = max(0.0, float(incoming_qty))

    if len(historical_demand_arr) >= 7:
        h_mean = max(1.0, float(np.mean(historical_demand_arr)))
        h_std = max(0.5, float(np.std(historical_demand_arr)))
        spike_rate = float(np.mean(historical_demand_arr > (h_mean + 1.5 * h_std)))
    else:
        spike_rate = 0.05

    return {
        "stock_to_7d_ratio": avail / max(1.0, vel7 * 7.0),
        "sales_velocity_7d": vel7,
        "forecast_velocity_7d": f_vel7,
        "lead_time_days": lt,
        "incoming_ratio": inc / max(1.0, f_vel7 * lt),
        "dow": float(dow),
        "turnover_ratio": (vel7 * 30.0) / max(1.0, avail + 1.0),
        "historical_spike_rate": round(spike_rate, 5),
    }


def _get_effective_lead_time_map(db: Session) -> dict[int, float]:
    """Blend supplier nominal lead time with observed/backfilled SupplierLeadTimeRecord history."""
    rows = (
        db.query(SupplierLeadTimeRecord.supplier_id, func.avg(SupplierLeadTimeRecord.actual_days))
        .group_by(SupplierLeadTimeRecord.supplier_id)
        .all()
    )
    return {sid: round(float(avg_d), 2) for sid, avg_d in rows if sid is not None and avg_d is not None}
