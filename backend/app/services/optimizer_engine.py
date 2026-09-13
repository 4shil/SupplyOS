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
    fin = get_financial_overview(db, warehouse_id=warehouse_id)
    available_budget = float(budget_limit) if budget_limit is not None else float(fin["budget"]["available_budget"])
    risks = predict_stockout_probabilities(db)
    if warehouse_id is not None:
        risks = [r for r in risks if r["warehouse_id"] == warehouse_id]

    products_by_id = {p.id: p for p in db.query(Product).all()}

    candidates = []
    for r in risks:
        if not r["is_active"] or r["recommended_reorder_qty"] <= 0:
            continue
        prod = products_by_id.get(r["product_id"])
        if not prod or prod.unit_cost <= 0:
            continue

        # Storage capacity ceiling inside the rack
        free_capacity = max(0, int(r["max_capacity"] - r["quantity_on_hand"] - r["incoming_qty"]))
        desired_qty = min(int(r["recommended_reorder_qty"]), max(prod.min_order_qty, free_capacity))
        if desired_qty <= 0:
            continue
        moq = min(int(prod.min_order_qty), desired_qty)
        margin = max(1.0, float(prod.selling_price - prod.unit_cost))
        risk_weight = 1.0 + (float(r["stockout_probability"]) / 100.0) * 4.0
        # Value per unit purchased: combines contribution margin and stockout prevention urgency
        unit_utility = margin * risk_weight

        candidates.append({
            "inventory_record_id": r["inventory_record_id"],
            "product_id": prod.id,
            "sku": prod.sku,
            "product_name": prod.name,
            "warehouse_id": r["warehouse_id"],
            "warehouse_name": r["warehouse_name"],
            "supplier_id": prod.supplier_id,
            "supplier_name": r["supplier_name"],
            "unit_cost": float(prod.unit_cost),
            "selling_price": float(prod.selling_price),
            "unit_margin": round(margin, 2),
            "moq": moq,
            "desired_qty": desired_qty,
            "current_available": r["current_available"],
            "incoming_qty": r["incoming_qty"],
            "coverage_days": r["coverage_days"],
            "stockout_probability": r["stockout_probability"],
            "severity": r["severity"],
            "unit_utility": unit_utility,
        })

    if not candidates:
        return {
            "budget_limit": round(available_budget, 2),
            "total_recommended_cost": 0.0,
            "remaining_budget": round(available_budget, 2),
            "unconstrained_needed_cost": 0.0,
            "budget_shortfall": 0.0,
            "expected_profit_protected": 0.0,
            "recommended_items": [],
            "deferred_items": [],
            "comparison_vs_fixed_threshold": {
                "milp_budget_compliant": True,
                "fixed_budget_compliant": True,
                "fixed_threshold_cost": 0.0,
                "milp_cost": 0.0,
                "shortage_risk_covered_pct": 100.0,
                "fixed_shortage_risk_covered_pct": 100.0,
                "purchasing_efficiency_gain_pct": 0.0,
            },
        }

    n = len(candidates)
    unconstrained_cost = sum(c["desired_qty"] * c["unit_cost"] for c in candidates)

    # Variables: [q_0..q_{n-1}, z_0..z_{n-1}] where q_i = order qty, z_i in {0, 1}
    # Objective: minimize -sum(unit_utility_i * q_i) + small penalty on z_i to avoid trivial tiny orders
    c_obj = np.zeros(2 * n, dtype=float)
    for i, cand in enumerate(candidates):
        c_obj[i] = -cand["unit_utility"]
        c_obj[n + i] = 0.05 * cand["unit_cost"]

    integrality = np.ones(2 * n, dtype=int)
    lb = np.zeros(2 * n, dtype=float)
    ub = np.zeros(2 * n, dtype=float)
    for i, cand in enumerate(candidates):
        ub[i] = float(cand["desired_qty"])
        ub[n + i] = 1.0

    # Constraints:
    # 1. sum(unit_cost_i * q_i) <= available_budget
    # 2. For each i: q_i - desired_qty_i * z_i <= 0
    # 3. For each i: q_i - moq_i * z_i >= 0  =>  -q_i + moq_i * z_i <= 0
    A_rows = []
    b_ub = []

    budget_row = np.zeros(2 * n, dtype=float)
    for i, cand in enumerate(candidates):
        budget_row[i] = cand["unit_cost"]
    A_rows.append(budget_row)
    b_ub.append(max(0.0, available_budget))

    for i, cand in enumerate(candidates):
        r_max = np.zeros(2 * n, dtype=float)
        r_max[i] = 1.0
        r_max[n + i] = -float(cand["desired_qty"])
        A_rows.append(r_max)
        b_ub.append(0.0)

        r_min = np.zeros(2 * n, dtype=float)
        r_min[i] = -1.0
        r_min[n + i] = float(cand["moq"])
        A_rows.append(r_min)
        b_ub.append(0.0)

    A = np.vstack(A_rows)
    constraints = LinearConstraint(A, lb=-np.inf * np.ones(len(b_ub)), ub=np.array(b_ub, dtype=float))
    res = milp(c=c_obj, integrality=integrality, bounds=Bounds(lb, ub), constraints=constraints)

    recommended = []
    deferred = []
    total_cost = 0.0
    total_profit = 0.0
    total_risk_mass = sum(c["stockout_probability"] for c in candidates)
    covered_risk_mass = 0.0

    q_sol = np.round(res.x[:n]).astype(int) if res.success and res.x is not None else np.zeros(n, dtype=int)

    for i, cand in enumerate(candidates):
        qty = int(max(0, q_sol[i]))
        if qty > 0:
            cost = round(qty * cand["unit_cost"], 2)
            benefit = round(qty * cand["unit_margin"], 2)
            total_cost += cost
            total_profit += benefit
            covered_risk_mass += cand["stockout_probability"] * (qty / max(1, cand["desired_qty"]))
            partial_note = (
                f"Scaled to {qty}/{cand['desired_qty']} units to respect budget limit while preventing stockout."
                if qty < cand["desired_qty"]
                else f"Full recommended replenishment ({qty} units) prioritized due to {cand['stockout_probability']}% stockout risk and ₹{cand['unit_margin']} unit margin."
            )
            recommended.append({
                **cand,
                "optimized_qty": qty,
                "estimated_cost": cost,
                "expected_profit": benefit,
                "priority_reason": partial_note,
            })
        else:
            deferred.append({
                **cand,
                "optimized_qty": 0,
                "estimated_cost": round(cand["desired_qty"] * cand["unit_cost"], 2),
                "defer_reason": (
                    f"Deferred due to budget cap (₹{available_budget:,.0f}); lower stockout urgency ({cand['stockout_probability']}%) "
                    f"or MOQ cost (₹{cand['moq'] * cand['unit_cost']:,.0f}) than higher-priority SKUs."
                ),
            })

    recommended.sort(key=lambda x: (x["stockout_probability"], x["expected_profit"]), reverse=True)
    deferred.sort(key=lambda x: x["stockout_probability"], reverse=True)

    # Compare against naive Fixed-Threshold Replenishment (orders 2*min_threshold - available sequentially without budget/margin optimization)
    fixed_total_cost = 0.0
    fixed_profit = 0.0
    fixed_risk_covered = 0.0
    fixed_budget_rem = available_budget
    fixed_compliant = True
    for c in candidates:
        naive_cost = c["desired_qty"] * c["unit_cost"]
        fixed_total_cost += naive_cost
        if fixed_budget_rem >= naive_cost:
            fixed_budget_rem -= naive_cost
            fixed_profit += c["desired_qty"] * c["unit_margin"]
            fixed_risk_covered += c["stockout_probability"]
        else:
            fixed_compliant = False

    milp_risk_pct = round(covered_risk_mass / max(1e-6, total_risk_mass) * 100.0, 1)
    fixed_risk_pct = round(fixed_risk_covered / max(1e-6, total_risk_mass) * 100.0, 1)
    milp_eff = total_profit / max(1.0, total_cost)
    fixed_eff = fixed_profit / max(1.0, min(available_budget, fixed_total_cost))
    eff_gain = round(((milp_eff - fixed_eff) / max(0.01, fixed_eff)) * 100.0, 1) if fixed_eff > 0 else 0.0

    return {
        "budget_limit": round(available_budget, 2),
        "total_recommended_cost": round(total_cost, 2),
        "remaining_budget": round(max(0.0, available_budget - total_cost), 2),
        "unconstrained_needed_cost": round(unconstrained_cost, 2),
        "budget_shortfall": round(max(0.0, unconstrained_cost - available_budget), 2),
        "expected_profit_protected": round(total_profit, 2),
        "recommended_items": recommended,
        "deferred_items": deferred,
        "comparison_vs_fixed_threshold": {
            "milp_budget_compliant": total_cost <= available_budget + 1e-6,
            "fixed_budget_compliant": fixed_compliant,
            "fixed_threshold_cost": round(fixed_total_cost, 2),
            "milp_cost": round(total_cost, 2),
            "shortage_risk_covered_pct": milp_risk_pct,
            "fixed_shortage_risk_covered_pct": fixed_risk_pct,
            "purchasing_efficiency_gain_pct": eff_gain,
        },
    }


def run_strategy_backtest(
    db: Session,
    *,
    days: int = 60,
    cycle_budget: float = 55000.0,
) -> dict:
    """
    Fair controlled historical backtest comparing three purchasing policies
    over the exact same historical demand tail, initial stocks, lead times, and cycle budgets:
      1. Conventional fixed-threshold replenishment (FIFO under budget)
      2. Forecast-based replenishment without budget optimization (FIFO under budget)
      3. ML-informed, budget-constrained MILP optimization
    """
    from app.models import DemandHistory

    products = db.query(Product).filter(Product.is_archived == False).order_by(Product.id.asc()).all()
    if not products:
        return {"days": days, "cycle_budget": cycle_budget, "strategies": [], "provenance_note": "No products available."}

    series_by_pid: dict[int, list[float]] = {}
