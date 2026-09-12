import json
import logging
import shutil
import subprocess
import sys
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import DemandHistory, ForecastModelRun, ForecastPoint, Product, TrainingJob, utcnow

logger = logging.getLogger(__name__)
WORKER_PATH = Path(__file__).resolve().with_name("gpu_worker.py")


def _find_cuda_python_exe() -> Optional[str]:
    """
    Return the path to a Python executable that has PyTorch CUDA available.
    Checks current sys.executable first, then common Windows Python binaries on PATH.
    """
    candidates = [sys.executable]
    for name in ("python", "python3", "python3.13", "python3.12"):
        found = shutil.which(name)
        if found and found not in candidates:
            candidates.append(found)

    probe_code = (
        "import json, torch; "
        "print(json.dumps({'gpu': torch.cuda.is_available(), "
        "'name': torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU', "
        "'torch': torch.__version__}))"
    )
    best_cpu: Optional[str] = None
    for exe in candidates:
        try:
            proc = subprocess.run(
                [exe, "-c", probe_code],
                capture_output=True,
                text=True,
                timeout=25,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                info = json.loads(proc.stdout.strip().splitlines()[-1])
                if info.get("gpu"):
                    return exe
                if best_cpu is None:
                    best_cpu = exe
        except Exception:
            continue
    return best_cpu


@lru_cache(maxsize=1)
def get_compute_hardware_status() -> dict:
    """Detect GPU/CUDA PyTorch availability once per process."""
    exe = _find_cuda_python_exe()
    if not exe:
        return {
            "gpu_available": False,
            "device": "cpu",
            "device_name": "CPU (Prophet / scikit-learn)",
            "torch_version": None,
            "python_exe": None,
            "prophet_note": "Prophet (cmdstanpy) runs on CPU; PyTorch GPU neural forecaster unavailable.",
        }

    try:
        proc = subprocess.run(
            [exe, str(WORKER_PATH)],
            input=json.dumps({"action": "probe"}),
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        info = json.loads(proc.stdout.strip().splitlines()[-1])
        info["python_exe"] = exe
        info["prophet_note"] = "Prophet always runs on CPU (Stan); PyTorch Neural Forecaster uses CUDA GPU when available."
        return info
    except Exception as exc:
        logger.warning("GPU probe failed: %s", exc)
        return {
            "gpu_available": False,
            "device": "cpu",
            "device_name": "CPU",
            "torch_version": None,
            "python_exe": None,
            "prophet_note": "Prophet runs on CPU.",
        }


def train_products_gpu_batch(db: Session, product_ids: list[int]) -> tuple[dict, list[ForecastModelRun]]:
    """
    Train the PyTorch GPU Neural Forecaster across `product_ids` using chronological
    train/test splits and persist ForecastModelRun + ForecastPoint rows to SQLite.
    """
    hw = get_compute_hardware_status()
    exe = hw.get("python_exe")
    if not exe:
        raise RuntimeError("PyTorch runtime not found for GPU forecasting.")

    products = db.query(Product).filter(Product.id.in_(product_ids)).order_by(Product.id.asc()).all()
    payload_products = []
    for prod in products:
        rows = (
            db.query(DemandHistory.date, DemandHistory.quantity)
            .filter(DemandHistory.product_id == prod.id)
            .order_by(DemandHistory.date.asc())
            .all()
        )
        payload_products.append({
            "product_id": prod.id,
            "sku": prod.sku,
            "series": [{"ds": r[0].isoformat(), "y": float(r[1])} for r in rows],
        })
