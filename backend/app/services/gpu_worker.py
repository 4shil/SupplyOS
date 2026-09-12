"""
Standalone PyTorch CUDA/CPU Time-Series Demand Forecaster.
Can be imported directly when `torch` is installed in the active environment,
or executed as a subprocess JSON worker using a CUDA-enabled Python interpreter.
"""
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn


def detect_compute_device() -> dict:
    cuda_ok = torch.cuda.is_available()
    return {
        "gpu_available": bool(cuda_ok),
        "device": "cuda:0" if cuda_ok else "cpu",
        "device_name": torch.cuda.get_device_name(0) if cuda_ok else "CPU",
        "torch_version": torch.__version__,
    }


class DemandResidualNet(nn.Module):
    """Lightweight residual MLP with product embeddings and temporal/lag features."""

    def __init__(self, num_products: int, num_features: int, emb_dim: int = 8, hidden: int = 128):
        super().__init__()
        self.emb = nn.Embedding(num_products, emb_dim)
        in_dim = emb_dim + num_features
        self.in_proj = nn.Linear(in_dim, hidden)
        self.act = nn.GELU()
        self.block1 = nn.Sequential(nn.Linear(hidden, hidden), nn.GELU(), nn.Dropout(0.1), nn.Linear(hidden, hidden))
        self.block2 = nn.Sequential(nn.Linear(hidden, hidden), nn.GELU(), nn.Dropout(0.1), nn.Linear(hidden, hidden))
        self.head = nn.Linear(hidden, 1)

    def forward(self, prod_idx: torch.Tensor, x: torch.Tensor) -> torch.Tensor:
        h = torch.cat([self.emb(prod_idx), x], dim=-1)
        h = self.act(self.in_proj(h))
        h = h + self.block1(h)
        h = h + self.block2(h)
        return self.head(h).squeeze(-1)


def _date_features(dates: pd.DatetimeIndex, min_ts: pd.Timestamp) -> np.ndarray:
    days_since = (dates - min_ts).days.to_numpy(dtype=np.float32) / 365.0
    dow = dates.day_of_week.to_numpy(dtype=np.float32)
    doy = dates.day_of_year.to_numpy(dtype=np.float32)
    is_weekend = (dow >= 5).astype(np.float32)
    return np.stack(
        [
            days_since,
            np.sin(2.0 * math.pi * dow / 7.0),
            np.cos(2.0 * math.pi * dow / 7.0),
            np.sin(2.0 * math.pi * doy / 365.25),
            np.cos(2.0 * math.pi * doy / 365.25),
            is_weekend,
        ],
        axis=1,
    ).astype(np.float32)
