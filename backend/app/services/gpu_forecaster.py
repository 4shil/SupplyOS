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
