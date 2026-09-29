# SupplyOS 3.0 — System Architecture

## 1. High-Level Architecture

SupplyOS 3.0 uses a local-first client-server architecture designed for ordinary Windows 11 student laptops without Docker, Redis, Kubernetes, or mandatory cloud dependencies:

```mermaid
flowchart LR
    UI["React 19 + TypeScript\nThree.js (3D Twin) + React Flow (SupplyFlow)"] -->|"REST JSON / CSV"| AUTH["Remote Auth Gate\n(Loopback open; proxied hosts gated)"]
    AUTH --> API["FastAPI Backend\n(Uvicorn + Asyncio Scheduler Lifespan)"]
    API --> OPS["Domain Services\n(Inventory, Orders, Finance, Security, Sandbox)"]
    API --> AUTO["SupplyOS Autopilot\n(Periodic Monitoring, Goals, Provenance)"]
    API --> BRAIN["SupplyBrain ML & OR Engine\n(Prophet, LightGBM, Isolation Forest, SciPy MILP)"]
    API --> FLOW["SupplyFlow DAG Engine\n(Cron Scheduler, Events, Pause/Cancel, Resume)"]
    API --> COP["Context-Aware Copilot\n(Grounded Tools, Cards, Encrypted Keys)"]
    OPS --> DB[("SQLite + SQLAlchemy\n(supplyos.db / Numeric 14,2)")]
    AUTO --> DB
    BRAIN --> DB
    BRAIN --> ART[("Local Model Artifacts\n(backend/models/*.joblib)")]
    FLOW --> DB
    COP --> DB
```

## 2. Backend Module Layout

- `backend/app/main.py`: FastAPI entry point, CORS + remote-access auth middleware (`auth_router`), lifespan startup DB migrations (`ensure_schema_migrations`), interrupted execution recovery (`recover_interrupted_executions`), background scheduler task (`scheduler_background_loop`), Swagger UI (`/docs`), and production `frontend/dist` static serving.
- `backend/app/models.py`: SQLAlchemy 2.0 ORM tables including operational ledgers (`Warehouse`, `Supplier`, `Product` with `is_archived`, `InventoryRecord`, `StockMovement`, `DemandHistory`, `Order`, `OrderItem`, `Shipment`), historical ML telemetry (`InventorySnapshot`, `SupplierLeadTimeRecord`, `StockoutEvent`), ML artifacts (`ForecastModelRun`, `ForecastPoint`, `TrainingJob`, `RiskModelRun`, `AnomalyModelRun`, `AnomalyAlert`), `SupplyFinance` (`BudgetPeriod`, `FinancialTransaction`, `PurchaseOrderDraft` using `Numeric(14, 2)`), `SupplyFlow` (`Workflow`, `WorkflowExecution`, `WorkflowNodeLog`, `ApprovalRequest`, `StockTransferRequest`, `AuditLog`), and `Autopilot` (`AutopilotConfig`, `AutopilotDecision`).
- `backend/app/services/security.py`: Shared `Decimal` rounding (`to_money`), SQLite `BEGIN IMMEDIATE` write locks (`acquire_write_lock`), HMAC-SHA256 key encryption (`encrypt_secret`/`decrypt_secret`), signed cookie tokens, and loopback vs remote host detection (`is_remote_request`).
- `backend/app/services/inventory_service.py` & `order_service.py`: Atomic inventory reservations, inbound order budget enforcement (`total_purchase_cost <= available_budget`), SKU-safe transfer execution, observed `InventorySnapshot` / `StockoutEvent` / `SupplierLeadTimeRecord` capture, FK-safe product archival, and event triggers (`dispatch_event_workflows`).
- `backend/app/services/finance_service.py`: `Decimal` cashflow aggregation (`cashflow_series`), committed vs settled expenditure separation, bounded budget inputs (`<= ₹100,000,000`), and safe `days_until_budget_exhaustion` clamping (`<= 3,650d`).
- `backend/app/services/forecaster.py`, `supply_brain.py`, & `optimizer_engine.py`: Chronological Prophet vs Moving-Average forecasters, shared train/inference LightGBM stockout feature extractor (`extract_stockout_risk_features`), rolling backtester, Isolation Forest scanner (with synthetic calibration kept distinct from live operational flags), SciPy HiGHS MILP purchase optimizer, and fair 60-day 3-strategy historical backtest (`run_strategy_backtest`).
- `backend/app/services/workflow_engine.py` & `scheduler_service.py`: Declarative DAG validator, persistent cron scheduler (`cron_matches`) with minute-slot idempotency keys, pause/resume/cancel lifecycle handlers, and downstream graph resumption after human approval (`_continue_from_resume_state`).
- `backend/app/services/autopilot_service.py`: Continuous/scheduled decision loop integrating Prophet/LightGBM/Isolation Forest/MILP with business objectives (`prevent_stockouts`, `conserve_cash`, `balanced`), model provenance strings, confidence %, transparent fallback status, and approval-gated staging.
- `backend/app/services/copilot_service.py`: History- and page-aware conversational assistant returning structured navigation cards and confirmation-gated workflow/replenishment proposals.

## 3. SupplyBrain, Autopilot & SupplyFlow Decision Pipeline

```mermaid
flowchart TD
    HIST["DemandHistory + InventorySnapshot +\nSupplierLeadTimeRecord"] --> FC["Prophet Forecaster\n(7d / 30d Demand + Uncertainty)"]
    HIST --> LGB["LightGBM Classifier\n(Shared Feature Extractor + Rolling Backtest)"]
    HIST --> ISO["Isolation Forest\n(Movement / Price Anomalies)"]
    FC --> OPT["SciPy MILP Optimizer\n(Max Risk-Weighted Margin <= Budget)"]
    LGB --> OPT
    FIN["SupplyFinance Active Budget"] --> OPT
    OPT --> AP["SupplyOS Autopilot / SupplyFlow DAG\n(Goal Policy + PO Drafts + Transfer Match)"]
    AP --> APR{"Manager Approval\n(ApprovalRequest)"}
    APR -- Approved --> TX["Commit Orders + Budget +\nResume Downstream DAG Nodes"]
    APR -- Rejected / Cancelled --> REJ["Close Drafts (Zero Spend Committed)"]
```

## 4. Measured Runtime Footprint (Windows 11 Local Host)

- **Frontend Bundle (`pnpm run build`):** `tsc --noEmit && vite build` transformed 2,185 modules in `5.65s`. Split chunks: main app `61.58 kB` (`16.10 kB` gzip), `AutomationsPage` `@xyflow/react` `296.83 kB` (`98.68 kB` gzip), `three-vendor` `1,123.03 kB` (`312.49 kB` gzip), page bundles `8.7–32.1 kB` raw.
- **Backend Memory:** Uvicorn process `240.9 MB` RAM resident working set after startup and model queries.
- **Storage (`backend/`):** Demo SQLite DB (`supplyos.db`) = `4,572 KB`; 53 saved model artifacts (`backend/models/`) = `1,135.8 KB`.
- **Warm API Latencies (`127.0.0.1:8000`):** `/api/health` `70.8 ms`, `/api/warehouses` `9.0 ms`, `/api/ml/overview` `16.8 ms`, `/api/ml/risk/summary` `3.0 ms`, `/api/ml/anomalies` `3.6 ms`, `/api/autopilot` `106.9 ms`, `/api/ml/strategy-comparison` `157.7 ms`, `/api/dashboard/overview` `271.7 ms`.
