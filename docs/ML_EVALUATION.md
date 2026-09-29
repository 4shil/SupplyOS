# SupplyOS 3.0 — ML Evaluation Report & Model Provenance

Every metric in this report was measured directly on the SupplyOS 3.0 seeded dataset (`backend/init_demo.py --reset --train-ml --model prophet`, executed in `26s` on local Windows 11 hardware). No hypothetical gains or unverified scores are reported.

---

## 1. Dataset Provenance & Limitations

- **Demand Time Series (`DemandHistory`):** `18,250` daily demand rows across `50` SKUs from `2025-12-13` to `2026-12-12` (`demand_sources = {"demo": 18250}`).
- **Historical Inventory Snapshots (`InventorySnapshot`):** `9,000` 180-day per-SKU daily stock level snapshots (`snapshot_sources = {"simulated_backfill": 9000}`), recorded alongside runtime `observed` snapshots on live stock edits and order deliveries.
- **Provenance Distinction:** Seeded 180-day snapshot windows and synthetic anomaly calibration datasets are explicitly tagged and separated in UI banners and API payloads from live warehouse movements (`observed`).

---

## 2. Demand Forecasting (Prophet vs Day-of-Week Baseline)

- **Model:** `prophet==1.6.0` (additive seasonality, `weekly_seasonality=True`, `daily_seasonality=False`, `interval_width=0.80`, `changepoint_prior_scale=0.05`, `fourier_order=2` on annual component when `300 <= span_days < 730`).
- **Chronological Split:** Strictly temporal holdout (last `30` days per SKU held out from training). Series with `< 30` days return `insufficient_data` with a clear UI warning.
- **Measured 50-SKU 30-Day Holdout Averages:**

| Metric (Mean Across 50 SKUs) | Prophet (CPU) | Moving-Average Baseline | Outcome |
|---|---:|---:|---|
| **MAE** | **3.48** | 3.74 | Prophet lowers MAE by `0.26` |
| **RMSE** | **4.27** | 4.63 | Prophet lowers RMSE by `0.36` |
| **WAPE (%)** | **26.91%** | 27.83% | Prophet beats baseline on **34 / 50 SKUs (68%)** |

*(Full 50-SKU Prophet training run completed in `19.4s` CPU-only.)*

---

