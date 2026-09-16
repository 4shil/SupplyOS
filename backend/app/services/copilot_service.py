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


def load_copilot_config() -> dict:
    path = settings.copilot_config_path
    if not path.exists():
        return {
            "api_endpoint": "https://api.openai.com/v1/chat/completions",
            "api_key": "",
            "model": "gpt-4o-mini",
        }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {
            "api_endpoint": data.get("api_endpoint", "https://api.openai.com/v1/chat/completions"),
            "api_key": decrypt_secret(data.get("api_key", "")),
            "model": data.get("model", "gpt-4o-mini"),
        }
    except Exception:
        return {
            "api_endpoint": "https://api.openai.com/v1/chat/completions",
            "api_key": "",
            "model": "gpt-4o-mini",
        }


def save_copilot_config(api_endpoint: str, api_key: Optional[str], model: str) -> dict:
    current = load_copilot_config()
    raw_key = current["api_key"] if (api_key is None or api_key.strip() == "") else api_key.strip()
    payload = {
        "api_endpoint": api_endpoint.strip(),
        "api_key": encrypt_secret(raw_key) if raw_key else "",
        "model": model.strip(),
    }
    settings.copilot_config_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return get_public_copilot_config()


def get_public_copilot_config() -> dict:
    cfg = load_copilot_config()
    return {
        "api_endpoint": cfg["api_endpoint"],
        "model": cfg["model"],
        "has_api_key": bool(cfg["api_key"]),
        "masked_key": _mask_key(cfg["api_key"]),
    }
