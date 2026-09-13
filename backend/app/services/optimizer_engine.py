from typing import Optional

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from sqlalchemy.orm import Session

from app.models import Product
from app.services.finance_service import get_financial_overview
from app.services.supply_brain import predict_stockout_probabilities


def optimize_purchasing_plan(
    db: Session,
    *,
    budget_limit: Optional[float] = None,
    warehouse_id: Optional[int] = None,
) -> dict:
    """
    Phase 4 — Decision Optimization Engine using SciPy MILP (HiGHS).
    Consumes Prophet/forecast demand, LightGBM stockout probability, product margin,
    supplier lead time, MOQ, storage capacity, incoming stock, and available budget.
    Also compares the MILP plan against a conventional fixed-threshold baseline.
    """
