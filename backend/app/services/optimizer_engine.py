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
    lead_by_pid: dict[int, int] = {}
    for p in products:
        hist = (
            db.query(DemandHistory.quantity)
            .filter(DemandHistory.product_id == p.id)
            .order_by(DemandHistory.date.asc())
            .all()
        )
        if len(hist) >= days + 21:
            series_by_pid[p.id] = [float(x[0]) for x in hist[-(days + 21) :]]
            lead_by_pid[p.id] = p.supplier.lead_time_days if p.supplier else 6

    active_prods = [p for p in products if p.id in series_by_pid]
    if not active_prods:
        return {"days": days, "cycle_budget": cycle_budget, "strategies": [], "provenance_note": "Insufficient demand history (>= 81 days required)."}

    def _simulate_policy(policy_name: str, label: str) -> dict:
        stock = {}
        pending: dict[int, list[tuple[int, int]]] = {}
        for p in active_prods:
            pre_mean = float(np.mean(series_by_pid[p.id][:21]))
            stock[p.id] = int(round(pre_mean * 11.0))
            pending[p.id] = []

        total_demand = 0.0
        unmet_demand = 0.0
        stockout_days = 0
        total_spend = 0.0
        gross_margin_earned = 0.0
        holding_cost = 0.0
        excess_units_acc = 0.0
        cycle_days = 14

        for t in range(days):
            hist_idx = 21 + t
            # Receive arrivals
            for p in active_prods:
                arr = sum(q for arr_t, q in pending[p.id] if arr_t == t)
                if arr > 0:
                    stock[p.id] += arr
                pending[p.id] = [(arr_t, q) for arr_t, q in pending[p.id] if arr_t > t]

            # Fulfill daily historical demand
            for p in active_prods:
                dem = series_by_pid[p.id][hist_idx]
                total_demand += dem
                sold = min(float(stock[p.id]), dem)
                unmet = max(0.0, dem - float(stock[p.id]))
                stock[p.id] = max(0, int(stock[p.id] - sold))
                if unmet > 0:
                    unmet_demand += unmet
                    stockout_days += 1
                elif stock[p.id] == 0:
                    stockout_days += 1

                unit_margin = max(0.0, float(p.selling_price) - float(p.unit_cost))
                gross_margin_earned += sold * unit_margin
                holding_cost += stock[p.id] * 0.12
                if stock[p.id] > p.min_stock_threshold * 2.5:
                    excess_units_acc += (stock[p.id] - p.min_stock_threshold * 2.5)

            # Replenishment cycle every 14 days under exact identical cycle budget
            if t % cycle_days == 0:
                rem_budget = float(cycle_budget)
                if policy_name == "fixed_threshold":
                    for p in active_prods:
                        in_tr = sum(q for _, q in pending[p.id])
                        net = stock[p.id] + in_tr
                        if net <= p.min_stock_threshold:
                            qty = max(p.min_order_qty, p.min_stock_threshold * 2 - net)
                            cost = qty * float(p.unit_cost)
                            if cost <= rem_budget and qty > 0:
                                rem_budget -= cost
                                total_spend += cost
                                pending[p.id].append((t + lead_by_pid[p.id], int(qty)))

                elif policy_name == "forecast_only":
                    for p in active_prods:
                        in_tr = sum(q for _, q in pending[p.id])
                        vel = float(np.mean(series_by_pid[p.id][hist_idx - 14 : hist_idx]))
                        target = int(round(vel * (14 + lead_by_pid[p.id])) + p.safety_stock)
                        need = max(0, target - (stock[p.id] + in_tr))
                        if need >= p.min_order_qty:
                            cost = need * float(p.unit_cost)
                            if cost <= rem_budget:
                                rem_budget -= cost
                                total_spend += cost
                                pending[p.id].append((t + lead_by_pid[p.id], int(need)))

                else:  # ml_milp
                    cands = []
                    for p in active_prods:
                        in_tr = sum(q for _, q in pending[p.id])
                        vel7 = float(np.mean(series_by_pid[p.id][hist_idx - 7 : hist_idx]))
                        vel21 = float(np.mean(series_by_pid[p.id][hist_idx - 21 : hist_idx]))
                        proj = max(vel7, vel21 * (1.0 + 0.1 * ((vel7 - vel21) / max(1.0, vel21))))
                        lt = lead_by_pid[p.id]
                        target = int(round(proj * (14 + lt)) + p.safety_stock)
                        need = max(0, target - (stock[p.id] + in_tr))
                        if need >= p.min_order_qty and float(p.unit_cost) > 0:
                            cov = (stock[p.id] + in_tr) / max(0.5, proj)
                            risk_p = float(np.clip(1.0 - cov / max(1.0, lt * 1.8), 0.05, 0.99))
                            margin = max(1.0, float(p.selling_price) - float(p.unit_cost))
                            cands.append((p, need, margin * (1.0 + 4.0 * risk_p)))

                    if cands:
                        m = len(cands)
                        c_vec = np.zeros(2 * m, dtype=float)
                        ub_vec = np.zeros(2 * m, dtype=float)
                        A_m = []
                        b_m = []
                        brow = np.zeros(2 * m, dtype=float)
                        for idx_c, (p, need, util) in enumerate(cands):
                            c_vec[idx_c] = -util
                            c_vec[m + idx_c] = 0.05 * float(p.unit_cost)
                            ub_vec[idx_c] = float(need)
                            ub_vec[m + idx_c] = 1.0
                            brow[idx_c] = float(p.unit_cost)
                        A_m.append(brow)
                        b_m.append(rem_budget)
                        for idx_c, (p, need, _) in enumerate(cands):
                            r1 = np.zeros(2 * m, dtype=float); r1[idx_c] = 1.0; r1[m + idx_c] = -float(need)
                            r2 = np.zeros(2 * m, dtype=float); r2[idx_c] = -1.0; r2[m + idx_c] = float(min(need, p.min_order_qty))
                            A_m.extend([r1, r2]); b_m.extend([0.0, 0.0])
                        sol = milp(
                            c=c_vec,
                            integrality=np.ones(2 * m, dtype=int),
                            bounds=Bounds(np.zeros(2 * m), ub_vec),
                            constraints=LinearConstraint(np.vstack(A_m), lb=-np.inf * np.ones(len(b_m)), ub=np.array(b_m)),
                        )
                        q_res = np.round(sol.x[:m]).astype(int) if sol.success and sol.x is not None else np.zeros(m, dtype=int)
                        for idx_c, (p, _, _) in enumerate(cands):
                            q_ord = int(max(0, q_res[idx_c]))
                            if q_ord > 0:
                                total_spend += q_ord * float(p.unit_cost)
                                pending[p.id].append((t + lead_by_pid[p.id], q_ord))

        total_slot_days = max(1, days * len(active_prods))
        avail_pct = round(max(0.0, (1.0 - unmet_demand / max(1.0, total_demand)) * 100.0), 2)
        return {
            "strategy_id": policy_name,
            "strategy_label": label,
            "stockout_events": stockout_days,
            "stockout_frequency_pct": round(stockout_days / total_slot_days * 100.0, 2),
            "unmet_demand_units": int(round(unmet_demand)),
            "inventory_availability_pct": avail_pct,
            "total_purchasing_spend": round(total_spend, 2),
            "avg_excess_inventory_units": round(excess_units_acc / max(1, days), 1),
            "simulated_realized_profit": round(gross_margin_earned - holding_cost, 2),
        }

    strategies = [
        _simulate_policy("fixed_threshold", "1. Conventional Fixed-Threshold"),
        _simulate_policy("forecast_only", "2. Forecast-Based (No Budget MILP)"),
        _simulate_policy("ml_milp", "3. ML-Informed MILP Optimization"),
    ]
    return {
        "days": days,
        "skus_evaluated": len(active_prods),
        "cycle_budget": round(cycle_budget, 2),
        "strategies": strategies,
        "provenance_note": (
            f"Controlled {days}-day historical DemandHistory replay under identical initial stock (11d mean) "
            f"and ₹{cycle_budget:,.0f} bi-weekly purchasing cycle budgets across all 3 policies."
        ),
    }
