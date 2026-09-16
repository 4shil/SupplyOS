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
