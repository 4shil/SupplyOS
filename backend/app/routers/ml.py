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
