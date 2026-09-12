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
