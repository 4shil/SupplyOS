import json
from datetime import date, timedelta
from typing import Optional

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AnomalyAlert,
    AnomalyModelRun,
    AuditLog,
    DemandHistory,
    FinancialTransaction,
    InventoryRecord,
    InventorySnapshot,
    Product,
    RiskModelRun,
    StockMovement,
    SupplierLeadTimeRecord,
)
from app.services.risk_engine import evaluate_inventory_risks, get_latest_trained_runs

RISK_MODEL_PATH = settings.models_dir / "lightgbm_risk_classifier.joblib"
ANOMALY_MODEL_PATH = settings.models_dir / "isolation_forest_anomaly.joblib"

RISK_FEATURES = [
    "stock_to_7d_ratio",
    "sales_velocity_7d",
    "forecast_velocity_7d",
    "lead_time_days",
    "incoming_ratio",
    "dow",
    "turnover_ratio",
    "historical_spike_rate",
]


def extract_stockout_risk_features(
    *,
    available_qty: float,
    incoming_qty: float,
    sales_velocity_7d: float,
    forecast_velocity_7d: float,
    lead_time_days: float,
    dow: float,
    historical_demand_arr: np.ndarray,
) -> dict[str, float]:
    """
    Shared deterministic feature extractor used identically during LightGBM training,
    rolling backtesting, and live inference (zero train-serve skew).
    """
    vel7 = max(0.25, float(sales_velocity_7d))
    f_vel7 = max(0.25, float(forecast_velocity_7d))
    lt = max(1.0, float(lead_time_days))
    avail = max(0.0, float(available_qty))
    inc = max(0.0, float(incoming_qty))

    if len(historical_demand_arr) >= 7:
        h_mean = max(1.0, float(np.mean(historical_demand_arr)))
        h_std = max(0.5, float(np.std(historical_demand_arr)))
        spike_rate = float(np.mean(historical_demand_arr > (h_mean + 1.5 * h_std)))
    else:
        spike_rate = 0.05

    return {
        "stock_to_7d_ratio": avail / max(1.0, vel7 * 7.0),
        "sales_velocity_7d": vel7,
        "forecast_velocity_7d": f_vel7,
        "lead_time_days": lt,
        "incoming_ratio": inc / max(1.0, f_vel7 * lt),
        "dow": float(dow),
        "turnover_ratio": (vel7 * 30.0) / max(1.0, avail + 1.0),
        "historical_spike_rate": round(spike_rate, 5),
    }


def _get_effective_lead_time_map(db: Session) -> dict[int, float]:
    """Blend supplier nominal lead time with observed/backfilled SupplierLeadTimeRecord history."""
    rows = (
        db.query(SupplierLeadTimeRecord.supplier_id, func.avg(SupplierLeadTimeRecord.actual_days))
        .group_by(SupplierLeadTimeRecord.supplier_id)
        .all()
    )
    return {sid: round(float(avg_d), 2) for sid, avg_d in rows if sid is not None and avg_d is not None}


def _build_lightgbm_dataset(db: Session) -> tuple[pd.DataFrame, dict]:
    """
    Build chronological training samples strictly from InventorySnapshot + DemandHistory
    + SupplierLeadTimeRecord (using real recorded/backfilled stock states instead of formula labels).
    """
    products = db.query(Product).filter(Product.is_archived == False).all()
    lead_time_obs = _get_effective_lead_time_map(db)

    rows = []
    observed_count = 0
    backfill_count = 0

    for prod in products:
        snaps = (
            db.query(InventorySnapshot)
            .filter(InventorySnapshot.product_id == prod.id)
            .order_by(InventorySnapshot.snapshot_date.asc())
            .all()
        )
        if len(snaps) < 35:
            continue

        hist_q = (
            db.query(DemandHistory.date, DemandHistory.quantity)
            .filter(DemandHistory.product_id == prod.id)
            .order_by(DemandHistory.date.asc())
            .all()
        )
        demand_by_date = {d: float(q) for d, q in hist_q}
        full_hist_vals = [float(q) for _, q in hist_q]

        base_lt = prod.supplier.lead_time_days if prod.supplier else 7
        eff_lt = int(round(lead_time_obs.get(prod.supplier_id, base_lt))) if prod.supplier_id else base_lt
        eff_lt = max(2, eff_lt)

        # Sample every 3rd day across snapshot trajectory to limit autocorrelation while keeping rich coverage
        for i in range(21, len(snaps) - eff_lt - 1, 3):
            cur = snaps[i]
            if cur.source == "observed":
                observed_count += 1
            else:
                backfill_count += 1

            # Past 7d and 21d velocities strictly prior to checkpoint i (zero future leakage)
            past_7 = np.array([float(snaps[k].daily_demand or demand_by_date.get(snaps[k].snapshot_date, 1.0)) for k in range(i - 7, i)], dtype=float)
            past_21 = np.array([float(snaps[k].daily_demand or demand_by_date.get(snaps[k].snapshot_date, 1.0)) for k in range(i - 21, i)], dtype=float)
            vel7 = float(np.mean(past_7))
            vel21 = float(np.mean(past_21))
            f_vel7 = vel21 * (1.0 + 0.08 * ((vel7 - vel21) / max(1.0, vel21)))

            # Prior demand slice strictly up to snapshot date
            prior_hist = np.array([q for d, q in hist_q if d <= cur.snapshot_date], dtype=float)
            if len(prior_hist) == 0:
                prior_hist = np.array(full_hist_vals[: max(7, i)], dtype=float)

            # Target label: Did an actual stockout event occur within the next supplier lead-time horizon?
            future_horizon = snaps[i + 1 : i + 1 + eff_lt]
            label = int(any(s.stockout_occurred or s.quantity_on_hand <= 0 for s in future_horizon))

            avail = max(0, cur.quantity_on_hand - cur.quantity_reserved)
            feats = extract_stockout_risk_features(
                available_qty=avail,
                incoming_qty=cur.incoming_qty,
                sales_velocity_7d=vel7,
                forecast_velocity_7d=f_vel7,
                lead_time_days=eff_lt,
                dow=cur.snapshot_date.weekday(),
                historical_demand_arr=prior_hist,
            )
            rows.append({
                "date": cur.snapshot_date,
                "product_id": prod.id,
                **feats,
                "label": label,
            })

    provenance = {
        "observed_snapshot_rows": observed_count,
        "simulated_backfill_rows": backfill_count,
        "total_rows": len(rows),
    }
    if not rows:
        return pd.DataFrame(), provenance
    return pd.DataFrame(rows).sort_values("date").reset_index(drop=True), provenance


def train_lightgbm_risk_model(db: Session) -> RiskModelRun:
    df, provenance = _build_lightgbm_dataset(db)
    if len(df) < 100 or df["label"].nunique() < 2:
        run = RiskModelRun(
            model_type="lightgbm",
            status="insufficient_data",
            train_rows=len(df),
            test_rows=0,
            warning_message=(
                "Insufficient historical inventory snapshots (<100 balanced windows); "
                "using transparent forecast-based coverage calculations instead."
            ),
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        return run

    # Rolling chronological 3-fold expanding-window evaluation + final tail holdout
    fold_metrics = []
    for frac_end in (0.60, 0.75, 0.90):
        tr_end = int(len(df) * (frac_end - 0.15))
        te_end = int(len(df) * frac_end)
        tr_f = df.iloc[:tr_end]
        te_f = df.iloc[tr_end:te_end]
        if len(tr_f) >= 60 and len(te_f) >= 20 and tr_f["label"].nunique() == 2 and te_f["label"].nunique() == 2:
            c_fold = LGBMClassifier(n_estimators=110, learning_rate=0.05, num_leaves=15, random_state=42, verbose=-1, n_jobs=2)
            c_fold.fit(tr_f[RISK_FEATURES], tr_f["label"])
            p_fold = c_fold.predict_proba(te_f[RISK_FEATURES])[:, 1]
            pred_fold = (p_fold >= 0.5).astype(int)
            fold_metrics.append({
                "f1": float(f1_score(te_f["label"], pred_fold, zero_division=0)),
                "pr_auc": float(average_precision_score(te_f["label"], p_fold)),
            })

    split_idx = int(len(df) * 0.8)
    train_df = df.iloc[:split_idx]
    test_df = df.iloc[split_idx:]

    clf = LGBMClassifier(
        n_estimators=120,
        learning_rate=0.05,
        num_leaves=15,
        class_weight="balanced",
        random_state=42,
        verbose=-1,
        n_jobs=2,
    )
    clf.fit(train_df[RISK_FEATURES], train_df["label"])

    probs = clf.predict_proba(test_df[RISK_FEATURES])[:, 1]
    preds = (probs >= 0.5).astype(int)
    y_true = test_df["label"].to_numpy()

    prec = float(precision_score(y_true, preds, zero_division=0))
    rec = float(recall_score(y_true, preds, zero_division=0))
    f1 = float(f1_score(y_true, preds, zero_division=0))
    pr_auc = float(average_precision_score(y_true, probs)) if len(np.unique(y_true)) > 1 else 0.0

    # Refit on full chronological snapshot history for live scoring
    full_clf = LGBMClassifier(
        n_estimators=120,
        learning_rate=0.05,
        num_leaves=15,
        class_weight="balanced",
        random_state=42,
        verbose=-1,
        n_jobs=2,
    )
    full_clf.fit(df[RISK_FEATURES], df["label"])

    importances = {
        feat: round(float(imp), 4)
        for feat, imp in zip(RISK_FEATURES, full_clf.feature_importances_ / max(1.0, float(np.sum(full_clf.feature_importances_))))
    }
    joblib.dump({"model": full_clf, "features": RISK_FEATURES, "provenance": provenance, "rolling_folds": fold_metrics}, RISK_MODEL_PATH, compress=3)

    prov_note = (
        f"Data provenance: {provenance['observed_snapshot_rows']} observed snapshot window(s), "
        f"{provenance['simulated_backfill_rows']} simulated backfill window(s)."
    )
    run = RiskModelRun(
        model_type="lightgbm",
        status="trained",
        train_rows=len(train_df),
        test_rows=len(test_df),
        precision=round(prec, 3),
        recall=round(rec, 3),
        f1=round(f1, 3),
        pr_auc=round(pr_auc, 3),
        feature_importances_json=json.dumps({**importances, "_rolling_folds_avg_f1": round(float(np.mean([m["f1"] for m in fold_metrics])), 3) if fold_metrics else round(f1, 3)}),
        artifact_path=str(RISK_MODEL_PATH),
        warning_message=prov_note,
    )
    db.add(run)
    db.add(
        AuditLog(
            actor="supplybrain",
            action="risk_model_trained",
            entity_type="risk_model_run",
            summary=f"Trained LightGBM stockout classifier on snapshot windows (F1={f1:.3f}, PR-AUC={pr_auc:.3f})",
        )
    )
    db.commit()
    db.refresh(run)
    return run


def predict_stockout_probabilities(db: Session, risks: Optional[list[dict]] = None) -> list[dict]:
    """
    Score stockout probabilities using the exact shared feature extraction function.
    Falls back explicitly to forecast-based coverage ratio when no trained LightGBM artifact exists.
    """
    if risks is None:
        risks = evaluate_inventory_risks(db)

    clf = None
    if RISK_MODEL_PATH.exists():
        try:
            clf = joblib.load(RISK_MODEL_PATH)["model"]
        except Exception:
            clf = None

    lead_time_obs = _get_effective_lead_time_map(db)
    recent_cutoff = date.today() - timedelta(days=7)
    vel_rows = (
        db.query(DemandHistory.product_id, func.avg(DemandHistory.quantity))
        .filter(DemandHistory.date >= recent_cutoff)
        .group_by(DemandHistory.product_id)
        .all()
    )
    vel_map = {pid: float(v or 1.0) for pid, v in vel_rows}

    # Pre-fetch historical demand vectors per product for exact shared spike_rate calculation
    all_hist_rows = (
        db.query(DemandHistory.product_id, DemandHistory.quantity)
        .order_by(DemandHistory.product_id.asc(), DemandHistory.date.asc())
        .all()
    )
    hist_arrays: dict[int, list[float]] = {}
    for pid, q in all_hist_rows:
        hist_arrays.setdefault(pid, []).append(float(q))

    today_dow = float(date.today().weekday())

    for r in risks:
        vel7 = vel_map.get(r["product_id"], max(1.0, r["avg_daily_forecast"]))
        f_vel7 = max(0.5, r["forecast_7d_demand"] / 7.0)
        sup_id = r.get("supplier_id")
        lead_time = float(lead_time_obs.get(sup_id, r["supplier_lead_time_days"])) if sup_id else float(r["supplier_lead_time_days"])
        avail = float(r["current_available"])
        incoming = float(r["incoming_qty"])

        if clf is not None:
            hist_arr = np.array(hist_arrays.get(r["product_id"], []), dtype=float)
            feats = extract_stockout_risk_features(
                available_qty=avail,
                incoming_qty=incoming,
                sales_velocity_7d=vel7,
                forecast_velocity_7d=f_vel7,
                lead_time_days=lead_time,
                dow=today_dow,
                historical_demand_arr=hist_arr,
            )
            feat_row = pd.DataFrame([feats], columns=RISK_FEATURES)
            prob = float(clf.predict_proba(feat_row)[0][1])
            basis = "lightgbm_classifier"
        else:
            cov = r["coverage_days"] if r["coverage_days"] is not None else 30.0
            prob = float(np.clip(1.0 - (cov / max(1.0, lead_time * 2.0)), 0.02, 0.99))
            basis = "forecast_coverage_fallback"

        r["stockout_probability"] = round(prob * 100.0, 1)
        r["risk_model_basis"] = basis
    return risks


def run_anomaly_detection(db: Session) -> dict:
    """
    Operational anomaly scanning via Isolation Forest across real demand spikes,
    stock movements, and supplier purchasing cost ratios.
    Calibration metrics on synthetic vectors are separated explicitly from live operational findings.
    """
    # 1. Synthetic Gaussian Calibration Check (explicitly separated from live DB labels)
    rng = np.random.default_rng(108)
    normal_pts = rng.normal(loc=[0.0, 1.0, 1.0], scale=[0.35, 0.2, 0.12], size=(180, 3))
    anomalous_pts = np.vstack([
        rng.uniform(low=[3.2, 2.8, 1.0], high=[6.0, 5.5, 1.2], size=(12, 3)),
        rng.uniform(low=[-5.5, 0.9, 1.6], high=[-3.0, 1.3, 2.8], size=(12, 3)),
    ])
    eval_x = np.vstack([normal_pts, anomalous_pts])
    eval_y = np.array([0] * len(normal_pts) + [1] * len(anomalous_pts))

    calib_iso = IsolationForest(n_estimators=120, contamination=0.02, random_state=42)
    calib_iso.fit(normal_pts)
    eval_pred = (calib_iso.predict(eval_x) == -1).astype(int)
    prec_val = float(precision_score(eval_y, eval_pred, zero_division=0))
    recall_val = float(recall_score(eval_y, eval_pred, zero_division=0))
    f1_val = float(f1_score(eval_y, eval_pred, zero_division=0))

    # 2. Live operational Isolation Forest scan over SQLite metrics
    alerts_created: list[AnomalyAlert] = []
    products = db.query(Product).filter(Product.is_archived == False).all()
    db.query(AnomalyAlert).filter(AnomalyAlert.is_simulated == False, AnomalyAlert.status == "open").delete()

    feature_rows = []
    meta_rows = []
    for p in products:
        hist = db.query(DemandHistory.quantity).filter(DemandHistory.product_id == p.id).order_by(DemandHistory.date.asc()).all()
        if len(hist) < 14:
            continue
        arr = np.array([float(x[0]) for x in hist], dtype=float)
        base_mean = max(1.0, float(np.mean(arr[:-3])))
        base_std = max(1.0, float(np.std(arr[:-3])))
        last_val = float(arr[-1])
        z_demand = (last_val - base_mean) / base_std

        mv_max = (
            db.query(func.max(func.abs(StockMovement.quantity_delta)))
            .filter(StockMovement.product_id == p.id)
            .scalar()
            or 0
        )
        mv_ratio = float(mv_max) / max(1.0, base_mean * 3.0)

        avg_tx = (
            db.query(func.avg(FinancialTransaction.amount))
            .filter(FinancialTransaction.product_id == p.id, FinancialTransaction.tx_type == "purchase_expense")
            .scalar()
        )
        price_ratio = float(avg_tx / max(1.0, float(p.unit_cost) * 30.0)) if avg_tx else 1.0

        feature_rows.append([z_demand, mv_ratio, price_ratio])
        meta_rows.append((p, last_val, base_mean, mv_max, price_ratio))

    flagged_count = 0
    if len(feature_rows) >= 5:
        x_live = np.array(feature_rows, dtype=float)
        live_iso = IsolationForest(n_estimators=120, contamination=0.08, random_state=42)
        labels = live_iso.fit_predict(x_live)
        scores = -live_iso.score_samples(x_live)
        joblib.dump({"model": live_iso}, ANOMALY_MODEL_PATH, compress=3)

        for idx, lbl in enumerate(labels):
            p, last_val, base_mean, mv_max, price_ratio = meta_rows[idx]
            z_d, mv_r, pr_r = feature_rows[idx]
            if lbl == -1 or z_d >= 2.6 or mv_r >= 2.2 or pr_r >= 1.45:
                flagged_count += 1
                if z_d >= 2.3:
                    cat = "demand_spike"
                    title = f"Unusual demand surge on {p.name}"
                    exp = f"Recent daily demand ({int(last_val)} units) exceeded baseline (~{round(base_mean, 1)}/day, z={round(z_d, 2)})."
                elif pr_r >= 1.4:
                    cat = "price_anomaly"
                    title = f"Elevated batch purchasing cost on {p.name}"
                    exp = f"Average batch transaction is ~{round(pr_r * 100 - 100)}% above expected 30-unit purchase baseline."
                else:
                    cat = "movement_spike"
                    title = f"Unusual stock movement volume on {p.name}"
                    exp = f"Largest stock movement ({int(mv_max)} units) exceeded typical daily throughput (~{round(base_mean, 1)}/day)."

                rec = db.query(InventoryRecord).filter(InventoryRecord.product_id == p.id).first()
                alert = AnomalyAlert(
                    category=cat,
                    severity="high" if (z_d >= 3.0 or pr_r >= 1.6) else "medium",
                    warehouse_id=rec.warehouse_id if rec else None,
                    product_id=p.id,
                    anomaly_score=round(float(scores[idx]), 3),
                    title=title,
                    explanation=exp,
                    status="open",
                    is_simulated=False,
                )
                db.add(alert)
                alerts_created.append(alert)

    run = AnomalyModelRun(
        model_type="isolation_forest",
        status="trained",
        samples_evaluated=len(feature_rows),
        anomalies_flagged=flagged_count,
        precision=round(prec_val, 3),
        recall=round(recall_val, 3),
        f1=round(f1_val, 3),
        artifact_path=str(ANOMALY_MODEL_PATH),
    )
    db.add(run)
    db.commit()

    return {
        "samples_evaluated": len(feature_rows),
        "anomalies_flagged": flagged_count,
        "operational_anomaly_rate_pct": round(flagged_count / max(1, len(feature_rows)) * 100.0, 1),
        "synthetic_calibration": {
            "label": "Synthetic Gaussian Calibration Check (Not Live Ground Truth)",
            "precision": round(prec_val, 3),
            "recall": round(recall_val, 3),
            "f1": round(f1_val, 3),
        },
        # Backward-compat keys preserved alongside explicit synthetic_calibration separation
        "benchmark_precision": round(prec_val, 3),
        "benchmark_recall": round(recall_val, 3),
        "benchmark_f1": round(f1_val, 3),
        "alerts": [
            {
                "id": a.id,
                "category": a.category,
                "severity": a.severity,
                "title": a.title,
                "explanation": a.explanation,
                "anomaly_score": a.anomaly_score,
            }
            for a in alerts_created
        ],
    }


def get_forecast_model_winners(db: Session) -> dict:
    """Compare Prophet vs Moving-Average baseline across all trained SKUs."""
    latest = get_latest_trained_runs(db)
    prophet_wins = 0
    baseline_wins = 0
    for run in latest.values():
        if run.status != "trained" or run.wape is None or run.baseline_wape is None:
            continue
        if run.wape <= run.baseline_wape:
            prophet_wins += 1
        else:
            baseline_wins += 1
    return {"prophet_wins": prophet_wins, "baseline_wins": baseline_wins, "total": prophet_wins + baseline_wins}
