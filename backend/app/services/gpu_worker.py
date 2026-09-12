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


def _build_supervised_rows(
    df: pd.DataFrame,
    prod_slot: int,
    min_ts: pd.Timestamp,
    y_mean: float,
    y_std: float,
    start_idx: int = 14,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Create lag + calendar feature matrix for a contiguous daily series."""
    dates = pd.DatetimeIndex(df["ds"])
    y = df["y"].to_numpy(dtype=np.float32)
    d_feats = _date_features(dates, min_ts)

    rows_x = []
    rows_y = []
    for t in range(start_idx, len(y)):
        lag1 = (y[t - 1] - y_mean) / y_std
        lag7 = (y[t - 7] - y_mean) / y_std
        lag14 = (y[t - 14] - y_mean) / y_std
        r7 = (float(np.mean(y[t - 7 : t])) - y_mean) / y_std
        r14 = (float(np.mean(y[t - 14 : t])) - y_mean) / y_std
        feat = np.concatenate([d_feats[t], np.array([lag1, lag7, lag14, r7, r14], dtype=np.float32)])
        rows_x.append(feat)
        rows_y.append((y[t] - y_mean) / y_std)

    if not rows_x:
        return np.empty((0, 11), dtype=np.float32), np.empty((0,), dtype=np.float32), np.empty((0,), dtype=np.int64)

    x_arr = np.stack(rows_x).astype(np.float32)
    y_arr = np.array(rows_y, dtype=np.float32)
    p_arr = np.full((len(rows_x),), prod_slot, dtype=np.int64)
    return x_arr, y_arr, p_arr


def _recursive_predict_batch(
    model: DemandResidualNet,
    device: torch.device,
    histories: list[list[float]],
    min_ts: pd.Timestamp,
    future_dates_list: list[pd.DatetimeIndex],
    y_means: list[float],
    y_stds: list[float],
) -> list[np.ndarray]:
    """Batched autoregressive multi-step forecasting across all SKUs on GPU/CPU."""
    model.eval()
    n_skus = len(histories)
    max_steps = max(len(fd) for fd in future_dates_list)
    d_feats_list = [_date_features(fd, min_ts) for fd in future_dates_list]
    prod_t = torch.arange(n_skus, dtype=torch.long, device=device)
    preds_per_sku: list[list[float]] = [[] for _ in range(n_skus)]
    bufs = [list(h) for h in histories]

    with torch.no_grad():
        for step in range(max_steps):
            batch_feats = np.zeros((n_skus, 11), dtype=np.float32)
            active_mask = []
            for s in range(n_skus):
                if step < len(future_dates_list[s]):
                    b = bufs[s]
                    ym, ys = y_means[s], y_stds[s]
                    lag_vec = np.array(
                        [
                            (b[-1] - ym) / ys,
                            (b[-7] - ym) / ys,
                            (b[-14] - ym) / ys,
                            (float(np.mean(b[-7:])) - ym) / ys,
                            (float(np.mean(b[-14:])) - ym) / ys,
                        ],
                        dtype=np.float32,
                    )
                    batch_feats[s, :6] = d_feats_list[s][step]
                    batch_feats[s, 6:] = lag_vec
                    active_mask.append(s)
            if not active_mask:
                break
            x_t = torch.from_numpy(batch_feats).to(device)
            out_norm = model(prod_t, x_t).detach().cpu().numpy()
            for s in active_mask:
                val = max(0.0, float(out_norm[s]) * y_stds[s] + y_means[s])
                preds_per_sku[s].append(val)
                bufs[s].append(val)
    return [np.array(p, dtype=np.float32) for p in preds_per_sku]


def _train_model(
    x_train: np.ndarray,
    y_train: np.ndarray,
    p_train: np.ndarray,
    num_products: int,
    device: torch.device,
    epochs: int = 70,
    batch_size: int = 2048,
) -> DemandResidualNet:
    torch.manual_seed(42)
    if device.type == "cuda":
        torch.cuda.manual_seed_all(42)

    model = DemandResidualNet(num_products=num_products, num_features=x_train.shape[1]).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=2.5e-3, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    loss_fn = nn.HuberLoss(delta=1.0)

    x_t = torch.from_numpy(x_train).to(device)
    y_t = torch.from_numpy(y_train).to(device)
    p_t = torch.from_numpy(p_train).to(device)
    n = x_t.shape[0]

    model.train()
    for _ in range(epochs):
        perm = torch.randperm(n, device=device)
        for i in range(0, n, batch_size):
            idx = perm[i : i + batch_size]
            opt.zero_grad(set_to_none=True)
            pred = model(p_t[idx], x_t[idx])
            loss = loss_fn(pred, y_t[idx])
            loss.backward()
            opt.step()
        sched.step()
    return model


def _moving_average_baseline(train_df: pd.DataFrame, horizon_dates: pd.DatetimeIndex, window: int = 7) -> np.ndarray:
    recent = float(train_df.tail(window)["y"].mean())
    dow_means = train_df.groupby(train_df["ds"].dt.day_of_week)["y"].mean().to_dict()
    overall = float(train_df["y"].mean())
    return np.array(
        [max(0.0, 0.6 * recent + 0.4 * float(dow_means.get(dt.day_of_week, overall))) for dt in horizon_dates],
        dtype=float,
    )


def train_batch_gpu(payload: dict) -> dict:
    """
    Train PyTorch GPU forecaster across a list of product series:
      payload = {
        "products": [{"product_id": int, "sku": str, "series": [{"ds": "YYYY-MM-DD", "y": float}]}],
        "models_dir": str,
        "min_training_days": int,
        "horizon_days": int,
      }
    """
    t0 = time.time()
    dev_info = detect_compute_device()
    device = torch.device(dev_info["device"])
    models_dir = Path(payload["models_dir"])
    models_dir.mkdir(parents=True, exist_ok=True)
    min_days = int(payload.get("min_training_days", 30))
    horizon_days = int(payload.get("horizon_days", 30))

    eligible = []
    results = []

    for item in payload["products"]:
        pid = int(item["product_id"])
        raw = item["series"]
        if not raw:
            results.append({
                "product_id": pid,
                "status": "insufficient_data",
                "warning_message": "No historical demand records found for this product.",
            })
            continue
        df = pd.DataFrame([{"ds": pd.Timestamp(r["ds"]), "y": float(r["y"])} for r in raw])
        df = df.groupby("ds", as_index=False)["y"].sum().sort_values("ds").reset_index(drop=True)
        if len(df) < min_days:
            results.append({
                "product_id": pid,
                "status": "insufficient_data",
                "train_rows": len(df),
                "train_start_date": df["ds"].min().date().isoformat(),
                "train_end_date": df["ds"].max().date().isoformat(),
                "warning_message": f"Only {len(df)} days of history available; at least {min_days} days required.",
            })
            continue
        eligible.append({"product_id": pid, "sku": item["sku"], "df": df})

    if not eligible:
        return {"device_info": dev_info, "elapsed_sec": round(time.time() - t0, 2), "results": results}

    # Global normalization and chronological split per product
    global_min_ts = min(e["df"]["ds"].min() for e in eligible)
    eval_splits = []
    full_x_list, full_y_list, full_p_list = [], [], []
    eval_x_list, eval_y_list, eval_p_list = [], [], []

    for slot, e in enumerate(eligible):
        df = e["df"]
        test_size = min(30, max(7, len(df) // 5))
        train_df = df.iloc[:-test_size].copy()
        test_df = df.iloc[-test_size:].copy()

        y_mean = float(train_df["y"].mean())
        y_std = max(1.0, float(train_df["y"].std()))

        ex, ey, ep = _build_supervised_rows(train_df, slot, global_min_ts, y_mean, y_std)
        eval_x_list.append(ex)
        eval_y_list.append(ey)
        eval_p_list.append(ep)

        fy_mean = float(df["y"].mean())
        fy_std = max(1.0, float(df["y"].std()))
        fx, fy, fp = _build_supervised_rows(df, slot, global_min_ts, fy_mean, fy_std)
        full_x_list.append(fx)
        full_y_list.append(fy)
        full_p_list.append(fp)

        eval_splits.append({
            "slot": slot,
            "product_id": e["product_id"],
            "sku": e["sku"],
            "df": df,
            "train_df": train_df,
            "test_df": test_df,
            "y_mean": y_mean,
            "y_std": y_std,
            "fy_mean": fy_mean,
            "fy_std": fy_std,
        })

    # 1. Train chronological evaluation model on GPU (strictly train splits only)
    eval_model = _train_model(
        np.concatenate(eval_x_list, axis=0),
        np.concatenate(eval_y_list, axis=0),
        np.concatenate(eval_p_list, axis=0),
        num_products=len(eligible),
        device=device,
    )

    # 2. Train full-history model on GPU for forward 30-day forecasts
    full_model = _train_model(
        np.concatenate(full_x_list, axis=0),
        np.concatenate(full_y_list, axis=0),
        np.concatenate(full_p_list, axis=0),
        num_products=len(eligible),
        device=device,
    )

    checkpoint_path = models_dir / "pytorch_gpu_forecaster.pt"
    torch.save(
        {
            "state_dict": full_model.state_dict(),
            "num_products": len(eligible),
            "device_trained_on": dev_info["device_name"],
            "product_ids": [e["product_id"] for e in eligible],
        },
        checkpoint_path,
    )

    eval_preds_all = _recursive_predict_batch(
        eval_model,
        device,
        [sp["train_df"]["y"].to_numpy(dtype=np.float32).tolist() for sp in eval_splits],
        global_min_ts,
        [pd.DatetimeIndex(sp["test_df"]["ds"]) for sp in eval_splits],
        [sp["y_mean"] for sp in eval_splits],
        [sp["y_std"] for sp in eval_splits],
    )
    future_dates_all = [
        pd.date_range(start=sp["df"]["ds"].max() + pd.Timedelta(days=1), periods=horizon_days, freq="D")
        for sp in eval_splits
    ]
    future_preds_all = _recursive_predict_batch(
        full_model,
        device,
        [sp["df"]["y"].to_numpy(dtype=np.float32).tolist() for sp in eval_splits],
        global_min_ts,
        future_dates_all,
        [sp["fy_mean"] for sp in eval_splits],
        [sp["fy_std"] for sp in eval_splits],
    )

    for sp in eval_splits:
        pid = sp["product_id"]
        slot = sp["slot"]
        df = sp["df"]
        train_df = sp["train_df"]
        test_df = sp["test_df"]

        y_true = test_df["y"].to_numpy(dtype=float)
        y_pred = eval_preds_all[slot]
        baseline_test = _moving_average_baseline(train_df, pd.DatetimeIndex(test_df["ds"]))

        mae = float(np.mean(np.abs(y_true - y_pred)))
        rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
        denom = float(np.sum(np.abs(y_true)))
        wape = float(np.sum(np.abs(y_true - y_pred)) / denom * 100.0) if denom > 1e-9 else 0.0

        b_mae = float(np.mean(np.abs(y_true - baseline_test)))
        b_rmse = float(np.sqrt(np.mean((y_true - baseline_test) ** 2)))
        b_wape = float(np.sum(np.abs(y_true - baseline_test)) / denom * 100.0) if denom > 1e-9 else 0.0

        # Empirical 80% conformal interval width from holdout residuals
        abs_res = np.abs(y_true - y_pred)
        q80 = float(np.quantile(abs_res, 0.80)) if len(abs_res) else 2.0

        future_dates = future_dates_all[slot]
        future_pred = future_preds_all[slot]
        baseline_future = _moving_average_baseline(df, future_dates)

        # Trend slope from 30d forecast vs prior 30d history
        recent_mean = float(df["y"].tail(30).mean())
        fut_mean = float(np.mean(future_pred))
        slope = (fut_mean - recent_mean) / 30.0
        rel = slope / max(1.0, recent_mean)
        trend_dir = "increasing" if rel > 0.003 else ("decreasing" if rel < -0.003 else "stable")

        points = []
        for idx in range(len(test_df)):
            yh = float(y_pred[idx])
            points.append({
                "date": test_df.iloc[idx]["ds"].date().isoformat(),
                "kind": "test_eval",
                "actual": round(float(y_true[idx]), 2),
                "yhat": round(yh, 2),
                "yhat_lower": round(max(0.0, yh - q80), 2),
                "yhat_upper": round(yh + q80, 2),
                "baseline_yhat": round(float(baseline_test[idx]), 2),
            })

        for idx in range(len(future_dates)):
            yh = float(future_pred[idx])
            horizon_spread = q80 * (1.0 + 0.015 * idx)
            points.append({
                "date": future_dates[idx].date().isoformat(),
                "kind": "forecast",
                "actual": None,
                "yhat": round(yh, 2),
                "yhat_lower": round(max(0.0, yh - horizon_spread), 2),
                "yhat_upper": round(yh + horizon_spread, 2),
                "baseline_yhat": round(float(baseline_future[idx]), 2),
            })

        results.append({
            "product_id": pid,
            "status": "trained",
            "train_rows": len(train_df),
            "test_rows": len(test_df),
            "train_start_date": train_df["ds"].min().date().isoformat(),
            "train_end_date": train_df["ds"].max().date().isoformat(),
            "test_start_date": test_df["ds"].min().date().isoformat(),
            "test_end_date": test_df["ds"].max().date().isoformat(),
            "mae": round(mae, 3),
            "rmse": round(rmse, 3),
            "wape": round(wape, 2),
            "baseline_mae": round(b_mae, 3),
            "baseline_rmse": round(b_rmse, 3),
            "baseline_wape": round(b_wape, 2),
            "trend_direction": trend_dir,
            "trend_slope": round(slope, 4),
            "artifact_path": str(checkpoint_path),
            "points": points,
        })

    return {
        "device_info": dev_info,
        "elapsed_sec": round(time.time() - t0, 2),
        "results": results,
    }


def _cli_main():
    raw = sys.stdin.read()
    cmd = json.loads(raw)
    if cmd.get("action") == "probe":
        print(json.dumps(detect_compute_device()))
        return
    out = train_batch_gpu(cmd)
    print(json.dumps(out))


if __name__ == "__main__":
    _cli_main()
