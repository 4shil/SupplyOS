# SupplyOS 2.0 — Academic Project Presentation Outline

## Slide 1: Title & Problem Statement
- **Project:** SupplyOS 2.0 — AI-Driven Warehouse Operating System
- **Problem:** Conventional warehouse software acts as passive CRUD tables with static threshold alerts and disconnected spreadsheets—leaving staff unable to anticipate seasonal spikes, manage tight purchasing budgets, or connect forecasts directly to approved execution.

## Slide 2: Unified Architecture & Tech Stack
- **Frontend:** React 19, TypeScript, Three.js / R3F (6-Mode 3D Digital Twin), `@xyflow/react` (SupplyFlow Canvas)
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, SQLite (`supplyos.db`)
- **SupplyBrain Intelligence:** Prophet (demand forecasting), LightGBM (stockout risk classification), Isolation Forest (anomaly detection), SciPy MILP (`HiGHS` purchasing optimizer)
- **AI Layer:** Controlled-tool SupplyOS Copilot with optional OpenAI-compatible external LLM + deterministic local mode

## Slide 3: 6-Mode Intelligent 3D Warehouse Twin
- Instanced low-poly Three.js warehouse with 6 live data lenses: Inventory Health, Predicted Shortages, Overstock Risk, Demand Intensity, Inventory Value (`₹`), and Recommended Movements.
- Clicking any rack opens plain-language risk status, forecast coverage, financial exposure, and direct restock actions (plus a low-power 2D table mode).

## Slide 4: SupplyFinance & MILP Budget Optimizer
- Live separation of **Available Funds**, **Committed PO Spend**, **Completed Expenditure**, **Sales Revenue**, **Gross Profit**, and **Stockout Margin at Risk**.
- Interactive What-If MILP simulator allocates scarce cash toward highest risk-weighted profit SKUs while respecting MOQs and storage capacity.

## Slide 5: SupplyBrain ML Pipeline & Observed Results
- **Forecasting (Prophet, tuned `fourier_order=2`):** `23.12%` 30-day holdout WAPE, beating the moving-average baseline on `41/50` SKUs.
- **Stockout Risk (LightGBM):** `F1 = 0.927`, `PR-AUC = 0.987` on chronological holdout.
- **Anomaly Detection (Isolation Forest):** `F1 = 0.923` on labelled operational benchmark (`6` alerts surfaced for human review).

## Slide 6: SupplyFlow Visual Automation Engine
- n8n-inspired graphical workflow canvas backed by 28 safe declarative Python nodes across Triggers, Intelligence, Logic, Optimization, Actions, and Human Approval checkpoints.
- Six ready-to-run templates (including *Intelligent Replenishment*, *Budget Guardian*, and *Inventory Watchdog*) enforce explicit manager approval before committing spend or orders.

## Slide 7: Mandatory 11-Step End-to-End Scenario
- Demand spike (`ELEC-101`) -> Prophet + LightGBM flag imminent shortage -> 3D rack indicator flips -> SupplyFlow triggers *Intelligent Replenishment* -> SupplyFinance exposes `₹25,000` budget constraint -> SciPy MILP prioritizes feasible PO drafts (`₹24,985`) -> Manager approves -> Orders commit, budget updates, and full execution history is auditable on the graph.
