# SupplyOS — Comprehensive Project Audit (`SUPPLYOS_AUDIT.md`)

**Audit Date:** 2026-12-13  
**Repository Root:** `c:\Users\ashil\AI-Projects\SupplyOS`  
**Audit Scope:** Full static code inspection, live API probing, SQLite schema/data verification, isolated 12-workflow execution testing, `pytest` execution, UI/UX & 3D scene evaluation, and ML pipeline trace. Zero source files or runtime application functionality were modified during this audit (all observed defects are documented unpatched per audit rules).

---

## 1. Executive Summary

- **What SupplyOS Currently Does:** **SupplyOS (v2.0)** is a local-first, full-stack warehouse, inventory, logistics, operational finance, and ML-driven automation platform. It combines a FastAPI + SQLite operational backend, an orthographic Three.js / React Three Fiber 3D warehouse twin, a Profit/Cost/Budget management engine (`SupplyFinance`), an n8n-inspired graphical workflow engine (`SupplyFlow` built with `@xyflow/react`), multi-model ML & mathematical optimization (`SupplyBrain`: Prophet demand forecasting, LightGBM stockout classification, Isolation Forest anomaly scanning, optional PyTorch CUDA neural forecaster, and SciPy `milp` budget optimizer), and an optional OpenAI-compatible AI Copilot.
- **Intended Target Users:** Ordinary small-to-medium warehouse employees, inventory managers, and shop owners who need plain-language recommendations and guided approvals without ML expertise, paired with an `Intelligence` / evaluation workspace suitable for a BCA final-year Data Science demonstration.
- **Primary Value Proposition:** Unifies operational CRUD, real-time 3D spatial risk visualization, time-series demand forecasting, budget-constrained mathematical replenishment optimization, and human-in-the-loop approval workflows inside a single lightweight local application (zero Docker/Redis/cloud lock-in).
- **Current Development Status:** Late-stage functional prototype / academic capstone (all 9 planned build phases implemented in code, built into `frontend/dist`, backed by `supplyos.db` and `pytest` tests).
- **Fully Functional Features:** Inventory/SKU/supplier CRUD & CSV I/O, inbound/outbound orders with stock reservation and atomic delivery ledger updates, 6-mode instanced 3D warehouse + 2D table fallback, Prophet chronological forecasting + Moving-Average baseline + `.joblib` persistence, SciPy `milp` budget-constrained optimizer, declarative 28-node DAG workflow engine with approval checkpoints, isolated scenario simulator, 11-step E2E demo, and deterministic grounded Copilot tools.
- **Partially Implemented Features:**
  - **LightGBM Stockout Classifier (`supply_brain.py:43-97`):** Real `LGBMClassifier` with chronological split, **but** trained on *synthetically simulated stock levels and stockout labels* (`rng.uniform(1.5, 22.0)` coverage days) rather than historical stockout records, plus a train-serve skew on `historical_spike_rate`.
  - **Isolation Forest Anomaly Detection (`supply_brain.py:244-258`):** Live anomaly scanner runs genuine `IsolationForest` on operational DB features, **but** reported Precision/Recall/F1 metrics (`0.923` F1) come from a hardcoded Gaussian/uniform synthetic testbed (`normal_pts`, `anomalous_pts`), not real DB labels.
  - **Workflow Scheduling (`workflows.schedule_cron`):** Workflows store `schedule_cron` strings (e.g., `"0 8 * * *"`), **but no background cron scheduler** is running in FastAPI lifespan to fire scheduled workflows automatically.
  - **SupplyFinance Budget Controls & Period Filtering:** Budget periods track spent/committed totals accurately, **but** manual order creation (`POST /api/orders`) does not enforce budget limits, and `BudgetPeriod.total_budget` has no upper validation cap.
- **Nonfunctional / Broken Behaviors Observed Live:**
  1. **Critical Live `500 Internal Server Error` (`finance_service.py:158`):** When an oversized active budget (`total_budget = 1819124562000.0` currently in live `supplyos.db` row `id=3`) causes `days_until_exhaustion` to exceed `datetime.date.max - today`, `date.today() + timedelta(days=...)` raises unhandled `OverflowError: date value out of range`. This simultaneously breaks `/api/finance/overview`, `/api/dashboard/overview`, `/api/ml/optimize`, `/api/system/simulate`, and `/api/copilot/query` with HTTP `500`.
  2. **`InventoryPage` Edit Pricing/MOQ Bug (`InventoryPage.tsx:242-254`):** Clicking `Edit` on a product row populates `name`, `sku`, `category`, `min_stock_threshold`, `safety_stock`, and `supplier_id` into React `form` state, **omitting** `unit_cost`, `selling_price`, and `min_order_qty` — silently resetting them to initial defaults (`25`, `40`, `10`) on save unless manually re-typed.
  3. **Incomplete Demo Reset (`seed.py:92-106`):** `POST /api/system/demo/load?reset=true` deletes core inventory/order tables but omits `BudgetPeriod`, `FinancialTransaction`, `WorkflowExecution`, `ApprovalRequest`, `AnomalyAlert`, and `AuditLog`, letting stale records accumulate across resets.
  4. **PyTorch Runtime Absent from `.venv` (`torch=NOT_INSTALLED`):** GPU forecasting relies on external PATH discovery (`_find_cuda_python_exe()`) via subprocess.
- **Does SupplyOS Genuinely Qualify as an AI/ML-Driven System?** **Yes, with documented caveats.** Prophet demand forecasting, SciPy MILP mixed-integer optimization, LightGBM risk scoring, and Isolation Forest scanning genuinely feed downstream risk labels, 3D rack colors, PO draft quantities, workflow branches, and financial shortfall alerts—making ML central rather than decorative—though LightGBM training labels and Isolation Forest F1 benchmarks rely heavily on synthetic constructions alongside real historical series.

---

## 2. Repository and Technology Stack

### 2.1 Directory Structure (Excluding `node_modules`, `.venv`, `dist`, `__pycache__`, `.pytest_cache`)

```text
SupplyOS/
├── ATTRIBUTION.md                  # Upstream licensing & attribution (MIT vs GPL-3.0 vs unlicensed)
├── LICENSE                         # MIT License text
├── README.md                       # Setup, architecture & verification guide
├── SUPPLYOS_AUDIT.md               # This audit report
├── SUPPLYOS_SCREENSHOTS.zip        # Zipped UI screenshots captured during live audit
├── start.bat / start.ps1           # Windows one-click startup scripts
├── audit/
│   └── screenshots/                # 14 PNG audit screenshots (01..14)
├── backend/
│   ├── init_demo.py                # CLI demo initializer & ML trainer
│   ├── pyproject.toml              # Python project metadata & pytest config
│   ├── requirements.txt            # Python package requirements
│   ├── data/
│   │   ├── copilot_config.json     # Local LLM endpoint/model/API-key JSON config
│   │   └── supplyos.db             # SQLite database (WAL mode)
│   ├── models/                     # 53 persisted .joblib / .pt artifacts (~1,110.9 KB total)
│   ├── app/
│   │   ├── main.py                 # FastAPI app, CORS, SPA static mount, lifespan hooks
│   │   ├── config.py               # Pydantic Settings (`SUPPLYOS_` env prefix)
│   │   ├── database.py             # SQLAlchemy engine, WAL/FK pragmas, SQLite in-place migrations
│   │   ├── models.py               # 20 SQLAlchemy 2.0 ORM tables
│   │   ├── schemas.py              # Pydantic v2 request/response schemas
│   │   ├── seed.py                 # Reproducible synthetic dataset generator (rng seed 42)
│   │   ├── routers/                # 9 modular FastAPI routers (copilot, dashboard, finance, inventory, ml, orders, system, warehouses, workflows)
│   │   └── services/               # 11 domain & ML services (copilot, finance, forecaster, gpu_forecaster, gpu_worker, inventory, optimizer_engine, order_service, risk_engine, supply_brain, workflow_engine)
│   └── tests/                      # pytest suite (conftest.py, test_api.py, test_inventory_and_orders.py, test_ml_engine.py, test_supplyos2.py)
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DATASET.md
│   ├── ML_EVALUATION.md
│   ├── PRESENTATION.md
│   ├── UI_REFERENCE.md
│   └── USER_GUIDE.md
└── frontend/
    ├── index.html
    ├── package.json / pnpm-lock.yaml / pnpm-workspace.yaml
    ├── tsconfig.json / vite.config.ts
    └── src/
        ├── App.tsx / main.tsx / index.css
        ├── api/ (client.ts, types.ts)
        ├── store/supplyStore.ts    # Zustand global UI & modal store
        ├── components/ (Charts.tsx, CopilotDrawer.tsx, OnboardingModal.tsx, QuickActionModals.tsx, Sidebar.tsx)
        ├── pages/ (OverviewPage.tsx, WarehousePage.tsx, InventoryPage.tsx, FinancePage.tsx, AutomationsPage.tsx, IntelligencePage.tsx)
        └── scene/ (WarehouseScene.tsx, geometry.ts, InstancedParts.tsx, layout.ts, StrategyCamera.tsx)
```

### 2.2 Stack, Installed Versions & Attribution

| Layer | Technology / Library | Declared Constraint | Observed Installed Version |
|---|---|---|---|
| **Frontend Core** | React + React DOM | `^19.0.0` | `react@19.0.0`, TypeScript `^5.7.2`, Vite `^6.0.11` |
| **3D Engine** | Three.js + React Three Fiber + Drei | `three@^0.180.0`, `@react-three/fiber@^9.0.0`, `@react-three/drei@^10.0.0`, `three-stdlib@^2.36.0` | Installed via pnpm (`three-vendor` chunk `1,096.71 KB` raw / `312.49 KB` gzip) |
| **Workflow Graph UI** | React Flow (`@xyflow/react`) | `^13.1.0` | `@xyflow/react@13.1.0` |
| **State & Icons** | Zustand + Lucide React | `zustand@^5.0.3`, `lucide-react@^0.475.0` | Installed via pnpm |
| **Backend API** | FastAPI + Uvicorn + Pydantic | `fastapi>=0.115.0`, `uvicorn>=0.32.0`, `pydantic>=2.10.0` | `fastapi==0.168.0`, `uvicorn==0.56.0`, `pydantic==2.14.4`, `pydantic-settings==2.16.4` |
| **Database** | SQLite (WAL + FK PRAGMA) + SQLAlchemy | `sqlalchemy>=2.0.36` | `sqlalchemy==2.1.10` |
| **ML & Optimization** | Prophet, LightGBM, scikit-learn, SciPy, Pandas, NumPy, Joblib | `prophet>=1.1.6`, `lightgbm>=4.5.0`, `scikit-learn>=1.5.2`, `scipy>=1.14.0` | `prophet==1.6.0`, `lightgbm==4.7.0`, `scikit-learn==1.10.0`, `scipy==1.18.1`, `pandas==3.1.2`, `numpy==2.5.5`, `joblib==1.6.0` |
| **Optional GPU ML** | PyTorch (external system interpreter probe) | Not in `requirements.txt` | `torch=NOT_INSTALLED` inside `backend/.venv` (discovered externally via PATH if present) |
| **HTTP / Testing** | HTTPX + Pytest | `httpx>=0.28.0`, `pytest>=8.3.3` | `httpx==0.29.0`, `pytest==9.2.0` |

**Upstream Repositories & Code Reuse (`ATTRIBUTION.md`):**
- `kengcc/3D-Warehouse-Dashboard` (unlicensed upstream): Conceptual visual & 3D inspiration (isometric orthographic strategy camera, low-poly instanced warehouse geometry, dark slate + amber palette, demand-based frameloop). Zero verbatim code copied; Three.js scene and 6-mode backend bindings built independently.
- `tanisheesh/LogiTrack` (GNU GPL v3.0): Conceptual reference for Prophet forecasting, MAE/RMSE/WAPE evaluation, and SQLite inventory schema. Zero GPL code copied to preserve MIT licensing cleanly.
- Independently created: SupplyOS backend API, SQLite schema, SupplyFinance, SupplyBrain (LightGBM, Isolation Forest, SciPy MILP, PyTorch worker), SupplyFlow DAG engine + React Flow UI, AI Copilot, and simulator.

### 2.3 Lines of Code Summary (Observed Source Files)

- **Backend Services (`backend/app/services/`):** `3,590` lines (`workflow_engine.py` 719, `inventory_service.py` 394, `gpu_worker.py` 384, `copilot_service.py` 359, `forecaster.py` 345, `supply_brain.py` 343, `order_service.py` 307, `finance_service.py` 276, `risk_engine.py` 265, `gpu_forecaster.py` 218, `optimizer_engine.py` 200).
- **Backend Routers, Core & Seed (`backend/app/`):** `2,732` lines (`seed.py` 454, `models.py` 382, `ml.py` 333, `system.py` 320, `dashboard.py` 299, `schemas.py` 250, `workflows.py` 220, `warehouses.py` 186, `inventory.py` 136, `finance.py` 132, `main.py` 65, `orders.py` 57, `database.py` 31, `config.py` 23, `copilot.py` 15, `__init__.py` 1).
- **Backend Tests (`backend/tests/`):** `309` lines across 5 files.
- **Frontend Source (`frontend/src/`):** `5,253` lines (`AutomationsPage.tsx` 686, `index.css` 685, `types.ts` 653, `FinancePage.tsx` 497, `IntelligencePage.tsx` 491, `InventoryPage.tsx` 431, `WarehousePage.tsx` 420, `OverviewPage.tsx` 329, `QuickActionModals.tsx` 292, `client.ts` 283, `OnboardingModal.tsx` 243, `geometry.ts` 212, `InstancedParts.tsx` 206, `CopilotDrawer.tsx` 193, `WarehouseScene.tsx` 176, `Charts.tsx` 164, `StrategyCamera.tsx` 104, `supplyStore.ts` 100, `Sidebar.tsx` 75, `App.tsx` 60, `layout.ts` 46, `main.tsx` 9).

### 2.4 System Architecture Diagram

```mermaid
flowchart LR
    subgraph Frontend ["React 19 + TypeScript (Vite Static Bundle)"]
        UI["Pages: Overview, Inventory, Finance, Intelligence"]
        TWIN["3D Twin: Three.js / R3F + InstancedMesh"]
        FLOWUI["SupplyFlow Canvas: @xyflow/react"]
        COPUI["Copilot Drawer + Modals"]
    end

    subgraph Backend ["FastAPI + Uvicorn (Port 8000)"]
        ROUTERS["9 REST Routers (/api/*) + Static SPA Mount"]
        CORE["Domain Services: Inventory, Orders, Finance, Simulator"]
        BRAIN["SupplyBrain: Prophet, LightGBM, IsolationForest, SciPy MILP"]
        FLOW["SupplyFlow Engine: DAG Validator, Executor, Approval Gate"]
        COP["Copilot Service: Controlled Tools + HTTP Client"]
    end

    subgraph Storage ["Local Persistence"]
        SQLITE[("SQLite WAL (supplyos.db)\n20 Tables")]
        MODELS[("Joblib / PT Artifacts\n(backend/models/*)")]
        CFG["copilot_config.json"]
    end

    EXT["Optional External\nOpenAI-Compatible LLM"]
    GPU["Optional Subprocess\nPyTorch CUDA Worker"]

    UI & TWIN & FLOWUI & COPUI -->|"REST JSON / CSV"| ROUTERS
    ROUTERS --> CORE & BRAIN & FLOW & COP
    CORE & BRAIN & FLOW & COP --> SQLITE
    BRAIN --> MODELS
    BRAIN -.->|"subprocess JSON"| GPU
    COP --> CFG
    COP -.->|"HTTPS Bearer"| EXT
```

---

## 3. Complete Feature Inventory

| Feature | Classification | Data Origin | Depends on ML? | Primary Source Files | Notes / Evidence |
|---|---|---|---|---|---|
| **Product, SKU & Category CRUD** | **Fully functional** (1 edit bug) | Real / Seed SQLite | No | `InventoryPage.tsx`, `inventory_service.py` | Verified CRUD & SQLite persistence; `Edit` modal bug omits cost/price/MOQ defaults (`InventoryPage.tsx:242-254`). |
| **Stock Adjustments & Audit Trail** | **Fully functional** | Real / Seed SQLite | No | `QuickActionModals.tsx`, `inventory_service.py:180-232` | Verified transactional `InventoryRecord` + `StockMovement` creation. |
| **Rack & Warehouse Location Assignment** | **Partially functional** | Real / Seed SQLite | No | `inventory_service.py:234-264`, `routers/inventory.py:94-104` | Backend endpoint works; no dedicated UI control to move an existing SKU to a new rack (`assign-location` unused in frontend). |
| **CSV Import/Export (Inventory, Demand, Finance)** | **Fully functional** | User CSV / SQLite | Optional | `inventory_service.py`, `finance_service.py`, `routers/ml.py:326-379` | Verified working endpoints and test assertions (`test_csv_export_and_import`). |
| **Inbound/Outbound Orders & Cargo Tracking** | **Fully functional** | Real / Seed SQLite | No | `order_service.py`, `InventoryPage.tsx` | Atomic outbound stock reservation, cargo weight tracking, delivery ledger & stock updates verified. |
| **6-Mode 3D Warehouse Twin & 2D List** | **Fully functional** | Live SQLite + ML | **Yes** | `WarehousePage.tsx`, `WarehouseScene.tsx`, `geometry.ts`, `routers/warehouses.py` | Instanced R3F rendering; 5-color health & ML risk/value/demand modes; verified in Chromium WebGL. |
| **Prophet Time-Series Forecasting + Baseline** | **Fully functional** | Synthetic 12m + CSV | **Yes (Core ML)** | `forecaster.py`, `routers/ml.py` | Chronological holdout split (`335/30`), MAE/RMSE/WAPE, `.joblib` artifacts, background training jobs. |
| **PyTorch Neural Forecaster (GPU)** | **Partially functional** | Synthetic 12m + CSV | **Yes (Core ML)** | `gpu_forecaster.py`, `gpu_worker.py` | Clean architectural implementation, but `torch` is **not** in `backend/.venv`; fails over unless global CUDA `python` exists on PATH. |
| **LightGBM Stockout Risk Classifier** | **Partially functional** | Real demand + **Synthetic stock** | **Yes (Core ML)** | `supply_brain.py:43-235` | Trains real `LGBMClassifier` with chronological split (`F1=0.927`), but stock states/labels during training are synthesized in-memory (`cycle_coverage_days`) rather than historical stock snapshots. |
| **Isolation Forest Anomaly Scanner** | **Partially functional** | Live ops + **Synthetic bench** | **Yes (Core ML)** | `supply_brain.py:237-385` | Fits live `IsolationForest` on operational z-scores/ratios, **but** reported Precision/Recall/F1 (`0.923`) measure a hardcoded synthetic Gaussian testbed, not real labelled alerts. |
| **SciPy MILP Budget Optimizer** | **Fully functional** | Live forecasts + Budget | **Yes (ML + OR)** | `optimizer_engine.py`, `FinancePage.tsx` | Genuine `scipy.optimize.milp` (HiGHS) maximizing risk-weighted margin subject to budget, MOQ, and rack capacity. |
| **SupplyFinance Ledger & Overview** | **Broken under extreme budget** (otherwise functional) | Seed / Live SQLite | **Yes (predictive)** | `finance_service.py`, `FinancePage.tsx` | Works normally for typical budgets, **crashes with HTTP `500 OverflowError`** at `finance_service.py:158` when large budgets overflow Python `date.max`. |
| **SupplyFlow Graph Editor & Execution Engine** | **Partially functional** | Live SQLite | **Yes** | `AutomationsPage.tsx`, `workflow_engine.py` | Real `@xyflow/react` UI, Kahn DAG validation, conditional branching, retries, node logs, and manager approval checkpoints; however `schedule_cron` has **no runtime scheduler**. |
| **Human Approval Queue (`ApprovalRequest`)** | **Fully functional** | Live SQLite | Consumes MILP/Flow | `workflow_engine.py:652-775`, `OverviewPage.tsx`, `AutomationsPage.tsx` | Prevents unauthorized PO spend/transfers; atomically creates orders and budget commits on `Approve`. |
| **AI Copilot Drawer** | **Fully functional** | Grounded JSON context | Calls MILP/Brain | `CopilotDrawer.tsx`, `copilot_service.py` | Offline controlled tools + grounded local fallback + optional external OpenAI endpoint; requires confirmation before mutations. |
| **Isolated Scenario Simulator & 11-Step E2E Demo** | **Fully functional** | Live DB / In-Memory | **Yes** | `routers/system.py:206-355`, `IntelligencePage.tsx` | `/simulate` verified non-mutating; `/demo/e2e-scenario` runs live Prophet/LightGBM/IsolationForest/MILP/SupplyFlow Steps 1–8. |
| **Warehouse Stock Transfers** | **Partially functional** | SupplyFlow generated | Rule/MILP heuristic | `workflow_engine.py:365-435, 716-745` | Schema & workflow execution exist; zero UI/API support for manual transfers outside `Overstock Prevention` automation (`stock_transfer_requests` rows = `0`). |
| **Workflow Cancellation & Toggle UI** | **Partially functional** (Backend only) | Live SQLite | No | `routers/workflows.py:165-190` | `/cancel` and `/toggle` endpoints exist cleanly in FastAPI; neither is wired into `AutomationsPage.tsx`. |

---

## 4. Complete UI/UX Audit

SupplyOS 2.0 implements a **tab-switched Single Page Application** on `/` (`App.tsx:49-58`) rather than URL sub-routes (browser back/forward does not switch tabs). Persistent chrome includes the `228px` dark sidebar ([Sidebar.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/components/Sidebar.tsx)), `58px` top bar ([App.tsx:37-47](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/App.tsx#L37-L47)), global `QuickActionModals`, `OnboardingModal`, and `CopilotDrawer`.

| Screen / Modal | Screenshots | Layout, Controls, Charts & Sources | Issues / Redundancy / UX Observations |
|---|---|---|---|
| **1. Overview** (`OverviewPage.tsx`) | [01_overview_briefing.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/01_overview_briefing.png) | Top briefing + quick buttons (`+ Add Stock`, `- Remove Stock`, `Create Order`, `3D Warehouse`); 4 Question KPIs (`.kpi-row-4`); conditional `.grid-2` for `Prepared Plans Awaiting Your Approval` + `Budget & Anomaly Alerts`; `.grid-3-2` for `Recommended Actions` (expandable `Why?`) + `System Activity Timeline` + `Upcoming Deliveries`. Consumes `/api/dashboard/overview`. | Clean plain language; no charts directly on Overview (forecasts moved to Intelligence). Clicking `Order` or `Approve` works in 1–2 clicks. **Bug:** Crashes on load if active budget triggers backend `OverflowError`. |
| **2. Warehouse** (`WarehousePage.tsx`) | [02_warehouse_3d_scene.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/02_warehouse_3d_scene.png), [03_warehouse_3d_inspector.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/03_warehouse_3d_inspector.png), [04_warehouse_2d_fallback.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/04_warehouse_2d_fallback.png) | Full-viewport `.scene-stage`; floating `.hud-top-left` with site selector, 6-mode selector, `3D View`/`2D List` toggle, `Sync`, legend filter chips; Three.js `Canvas`; slide-over `.inspector-drawer` (`360px`) for Racks, Docks, Trucks, or Sites. Consumes `/api/warehouses/scene`. | Rack inspector merges ML (`30d Demand`, `% risk`), plain advice, `Financial Impact`, and instant `Order` / `+ Add` / `- Remove`. **Gap:** Cannot jump directly from a rack item to its forecast chart in Intelligence or assign a different shelf. |
| **3. Inventory** (`InventoryPage.tsx`) | [05_inventory_products.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/05_inventory_products.png) | 4 sub-tabs (`Products`, `Orders & Cargo`, `AI PO Drafts`, `Suppliers & History`), CSV Export/Import, `+ New Product` / `+ New Order`, search + warehouse + stock-level filters, inline `+ Add` / `- Remove` / `Edit` / `Delete` and `Mark Received/Delivered`. | Clean table & filters. **Bug (`InventoryPage.tsx:242-254`):** Editing an existing product fails to load its current `unit_cost`, `selling_price`, and `min_order_qty`, resetting them to defaults (`25, 40, 10`) on save! Also `SKU` cannot be edited or manually changed once created in edit modal. |
| **4. Finance** (`FinancePage.tsx`) | [06_finance_overview.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/06_finance_overview.png), [07_finance_milp_optimizer.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/07_finance_milp_optimizer.png) | 4 sub-tabs (`Financial Overview`, `Budget Optimizer & What-If`, `Ledger`, `Product Margins`), `Edit Monthly Budget` & `+ Record Expense / Sale` modals. Overview shows 5 KPIs, SupplyBrain predictive finance `.kv-grid`, and 3 spend progress bars. Optimizer has slider + numeric input + MILP vs Fixed comparison + Prioritized vs Deferred tables. | Responsive What-If optimization (`~58ms` latency). **Issue:** Number input updates immediately on every keystroke (`onChange`) rather than debounced, and allows typing arbitrarily huge budgets (`>1e12`) which causes the live backend `500 OverflowError`. |
| **5. Automations** (`AutomationsPage.tsx`) | [08_automations_templates.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/08_automations_templates.png), [09_automations_supplyflow_editor.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/09_automations_supplyflow_editor.png) | 3 sub-tabs (`Ready-to-Use Automations`, `Pending Approvals`, `Visual Workflow Editor`). Editor renders 3-pane grid (`Node Palette` 200px, `@xyflow/react` 1fr, `Node Inspector` 245px) + bottom `Execution Log` table. | Fixed 2-row `smoothstep` layout wraps node output cleanly with `0` node overlaps. **Minor UX issue:** Running `Execute Workflow` inserts a banner above the canvas that pushes heights slightly; `schedule_cron` badge is shown in templates despite no live cron daemon. |
| **6. Intelligence** (`IntelligencePage.tsx`) | [10_intelligence_simulator.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/10_intelligence_simulator.png), [11_intelligence_e2e_demo.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/11_intelligence_e2e_demo.png), [12_intelligence_model_evaluation.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/12_intelligence_model_evaluation.png), [13_intelligence_settings_diagnostics.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/13_intelligence_settings_diagnostics.png) | Shared top buttons (`Scan Anomalies`, `Train Risk Classifier`); 4 sub-tabs: Alerts + LightGBM feature weights, Isolated Simulator + 11-Step E2E Demo, 5-KPI Model Benchmark + async retraining + custom interactive SVG `ForecastLineChart`, and LLM API Config + Demand CSV + Diagnostics. | Good technical isolation away from everyday users. **Weakness:** Notice `loadAll()` uses `useEffect(..., [])` instead of `[dataVersion]` (`IntelligencePage.tsx:88-90`), so switching back after Inventory updates doesn't auto-refresh unless manually triggered. |
| **AI Copilot Drawer** (`CopilotDrawer.tsx`) | [14_ai_copilot_drawer.png](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/14_ai_copilot_drawer.png) | `460px` right slide-over with 6 prompt chips, Markdown-formatted response cards (`FormattedCopilotText`), one-click confirmation buttons (`proposed_action`), and input form. | Controlled tools + plain fallback work zero-key. **Limitation:** Stateless per message (`messages` never sent back as conversation history to external LLM or local tools; `App.tsx` resets or only persists in mounted component memory). |

**Mobile Responsiveness (`index.css:695-748`):** Media queries at `1100px`, `900px`, and `760px` stack multi-column grids to 1 column and move the sidebar to a scrollable top strip (`sidebar-footer` becomes hidden `<=760px`, meaning `Setup Guide / Demo` becomes unreachable below `760px`, though `Ask Copilot` stays visible in `.topbar`).

### Non-Technical Warehouse Employee Interaction Counts

| Common Task | Shortest Path | Interactions Needed | Friction / Mistake Recovery |
|---|---|---|---|
| **Add a product** | `Inventory` tab -> `+ New Product` -> fill fields -> `Create Product` | **4** (+ fields) | Very easy; auto-generates SKU if left blank. |
| **Receive stock** | `Overview` -> `+ Add Stock` -> select SKU/qty -> `Review & Confirm` -> `Confirm Update` | **5** (including confirmation) | 2-step review prevents accidental typos cleanly. |
| **Remove stock** | `Overview` -> `- Remove Stock` -> select SKU/qty -> `Review & Confirm` -> `Confirm Update` | **5** | Rejects negative final stock (`Insufficient stock`). |
| **Create an order** | `Overview` -> `Create Order` -> choose type/SKU/qty -> `Confirm & Create Order` | **4** | Simple; outbound checks available stock atomically. |
| **Locate a product** | `Inventory` -> type in search box (`2` steps) OR `Warehouse` -> click shelf | **2–3** | Very fast via Inventory search or 2D list. |
| **Check financial info** | `Finance` tab -> view KPIs/spend bars | **1** | Plain INR values and shortfall alerts (except live OverflowError bug). |
| **Understand predictions** | `Overview` -> read `Recommended Actions` / `Why is this suggested?` | **1–2** | Zero ML jargon on Overview/Warehouse; clear plain English. |
| **Act on recommendations** | `Overview` -> click `Order N` on recommendation card -> `Confirm & Create Order` | **2–3** | Pre-fills supplier, product, warehouse, and qty automatically. |
| **Configure automations** | `Automations` -> `Run Now` on template (**2** clicks) or Visual Editor (`2–5`) | **2** (templates) | Ordinary users only need 2 clicks; advanced DAG editing stays optional. |
| **Recover from mistakes** | Counter-adjust via `+ Add`/`- Remove` or click `Reject` on Approval; **cannot undo** delivered orders or deleted products | Partial | Deleted products cascade-delete movements/demand; approved POs must be cancelled separately. |

---

## 5. 3D Warehouse Audit

- **Rendering Engine & Architecture (`WarehouseScene.tsx`, `InstancedParts.tsx`, `geometry.ts`, `layout.ts`):**
  - Uses **Three.js `0.180.0`** via **`@react-three/fiber@9.0.0`** (`OrthographicCamera`, `<Canvas frameloop="demand" dpr={[1, 1.5]} />`) and **`@react-three/drei`** (`<Grid />`, `<MapControls />`).
  - Batched instancing in `InstancedParts.tsx`: parts are grouped by `(kind, emissive, castShadow)` (`geometry.ts:206-215`) into shared `<instancedMesh>` draw calls with cached `Matrix4` transform buffers, drastically reducing WebGL draw calls on integrated GPUs.
- **Warehouse Layout & Geometry:**
  - Multi-warehouse campus lays sites out horizontally along `+X` every `180` scene units (`idx * 180` in `WarehouseScene.tsx:172`).
  - Each site (`54×44` slab, `6` loading bays on `DOCK_Z`, Aisles `A–D`, Racks `1–4`, Levels `1–3`) dynamically renders steel rack uprights, shelf decks, status-colored front beams, emissive rack-top beacons, palletized cartons (`1..4` cartons scaled by `ceil(quantity_on_hand / 110)`), and yard trucks bound to active loading dock orders (`loading`, `in_transit`, `scheduled`).
- **Camera Controls (`StrategyCamera.tsx`):**
  - Locked orthographic top-isometric strategy perspective (`enableRotate={false}`, offset `[52, 52, 52]`), left/right mouse pan + touch pan, middle/scroll dolly (`minZoom >= 7`, `maxZoom >= 34`), smooth 1.0s cubic-eased camera flight between warehouses, and `prefers-reduced-motion` support.
- **Interaction & Live Synchronization:**
  - Raycasting on instanced geometry (`onSelect(key)`) identifies `site:`, `rack:`, `dock:`, and `truck:` keys (`WarehousePage.tsx:127-142`). Switching warehouse, recording stock adjustments, completing deliveries, or running the E2E scenario increments Zustand's `dataVersion` (`supplyStore.ts`), triggering `fetchScene()` and updating rack beams/beacons/cartons live.
- **Color Coding & 6 AI Modes (`geometry.ts:31-68`, `WarehousePage.tsx:8-69`):**
  1. `current_inventory`: Backend-assigned `rack_color` (`green`, `yellow`, `red`, `blue`, `grey`).
  2. `predicted_shortages`: Driven by LightGBM `stockout_probability` (`>=65%` red, `30–64%` yellow, `<30%` green).
  3. `overstock_risk`: Excess capacity/coverage (`blue`) vs balanced (`green`).
  4. `demand_intensity`: Sum of 30d historical demand (`>=550` red, `>=300` yellow, `<300` blue).
  5. `inventory_value`: INR stock cost (`>=75,000` blue, `>=25,000` green, `<25,000` yellow).
  6. `recommended_movements`: Total recommended reorder (`>=120` red, `>0` yellow, excess `blue`, else `green`).
- **Performance Optimizations & Rendering Limitations:**
  - Static shadow caching (`gl.shadowMap.autoUpdate = false`, only updated on camera pan in `CampusLight.useFrame`), `frameloop="demand"`, and `dpr={[1, 1.5]}`.
  - **Limitations:** `layout.ts` hardcodes warehouse footprint & aisle coordinates (`A–D`, Racks `1–4`, 6 docks), so dynamically creating a 5th aisle (`E`) or `rack > 4` overlaps geometry boundaries or fails rack lookup cleanly (`assign_rack` accepts any char without layout validation); `StrategyCamera` disables rotation (`enableRotate={false}`), limiting rear inspection angles; `three-vendor` bundle is `1,096.71 KB` (`312.49 KB` gzip), though lazy-loaded only when visiting `Warehouse`.
- **Verdict:** The 3D warehouse is a **genuinely functional operational interface**, not merely decorative: every rack color reflects live inventory/LightGBM/valuation data, and clicking any rack directly triggers real stock edits (`+ Add` / `- Remove`) and pre-filled purchase orders (`Order N`).

---

## 6. Machine Learning Deep Audit

### 6.1 Model Inventory & Technical Trace

#### Model 1: Prophet Time-Series Demand Forecaster + Moving-Average Baseline
- **Algorithm & File:** `prophet.Prophet` (`prophet==1.6.0` / `cmdstanpy` CPU) vs day-of-week Moving-Average baseline in `backend/app/services/forecaster.py:28-249`.
- **Input Features & Preprocessing:** Daily demand series aggregated by `(ds, sum(y))` from `DemandHistory` (`forecaster.py:94`). Series `< 30` rows (`settings.min_training_days`) abort with `status="insufficient_data"` and a user warning.
- **Hyperparameters (`_fit_prophet`, lines 44–58):** `seasonality_mode="additive"`, `yearly_seasonality=(span_days >= 730)`, `weekly_seasonality=(span_days >= 14)`, `daily_seasonality=False`, `interval_width=0.80`, `changepoint_prior_scale=0.05`. For `300 <= span_days < 730` (the 365-day demo dataset), manually adds `add_seasonality("yearly", period=365.25, fourier_order=2)` to prevent boundary overfitting.
- **Baseline (`_moving_average_forecast`, lines 28–41):** Strictly fit on training slice: `0.6 * mean(last_7_days) + 0.4 * weekday_mean(train_df)`.
- **Train-Test Split & Leakage Prevention:** Chronological tail holdout (`test_size = min(30, max(7, len(df) // 5))` -> first `335` days train, last `30` days test on 365-day seed series). Refits a second model on full history (`df`) only *after* scoring `eval_model` on `test_df`. **Zero data leakage** in splitting/evaluation.
- **Outputs & Persistence:** Saves full-series artifact to `backend/models/prophet_product_{id}.joblib` (compressed level 3), logs `ForecastModelRun` metrics (`MAE`, `RMSE`, `WAPE`, `baseline_*`, `trend_direction`, `trend_slope`), and caches 30 `test_eval` + 30 `forecast` points (`yhat`, `yhat_lower`, `yhat_upper`) in `forecast_points`.
- **Observed Results:**
  - `init_demo.py --reset --train-ml --model prophet`: `50/50` models trained on CPU in **`18.4s`** (mean ~`0.37s/SKU` during batch seed; single SKU `ELEC-101` retrain measured **`1,259.7 ms`**).
  - Historical 50-SKU holdout evaluation documented in `docs/ML_EVALUATION.md`: avg Prophet `MAE=3.322`, `RMSE=4.172`, `WAPE=23.12%` vs Moving-Average baseline `MAE=3.835`, `RMSE=4.809`, `WAPE=26.15%`, beating baseline on `41/50` SKUs (`82%`).
  - Live single-SKU audit test (`ELEC-101` clean seed): `status="trained"`, `WAPE=26.61%`.

#### Model 2: PyTorch Residual Neural Demand Forecaster (`DemandResidualNet`)
- **Algorithm & File:** 2-block residual MLP (`emb_dim=8`, `hidden=128`, GELU, Dropout `0.1`) in `backend/app/services/gpu_worker.py:28-140`, orchestrated via `backend/app/services/gpu_forecaster.py`.
- **Features (11 + embedding):** Scaled `days_since`, cyclic `dow` (`sin/cos`), cyclic `doy` (`sin/cos`), `is_weekend`, standardized lags `(lag1, lag7, lag14)` and rolling means `(r7, r14)`. Autoregressive multi-step forecasting (`_recursive_predict_batch`) with empirical 10%–90% quantile conformal residual intervals on holdout.
- **Critical Environment Finding:** `torch` is **not installed** in `backend/.venv`. `get_compute_hardware_status()` scans system PATH Python executables (`_find_cuda_python_exe`); if found (previously verified on host RTX 2050 `2.6.0+cu124` in `16.59s`, `23.83%` WAPE), it runs via JSON stdin/stdout subprocess (`gpu_forecaster.py:98-180`). Without external PyTorch, `ui` disables the `PyTorch Neural Net` option (`GPU Unavailable`). In `test_ml_engine.py:70`, `if not hw.get("python_exe"): return` silently passes without exercising PyTorch if unavailable!

#### Model 3: LightGBM Stockout Risk Classifier
- **Algorithm & File:** `lightgbm.LGBMClassifier` (`n_estimators=120`, `learning_rate=0.05`, `num_leaves=15`, `n_jobs=2`) in `backend/app/services/supply_brain.py:43-235`.
- **Input Features (`RISK_FEATURES`, 8 features):** `stock_to_7d_ratio`, `sales_velocity_7d`, `forecast_velocity_7d`, `lead_time_days`, `incoming_ratio`, `dow`, `turnover_ratio`, `historical_spike_rate`.
- **Training & Validation Process (`_build_lightgbm_dataset`, `train_lightgbm_risk_model`):** Iterates weekly checkpoints (`idx` step `7`) across each SKU's `DemandHistory` (>=35 days) using real historical sales windows, orders chronologically, and uses an **80/20 time-ordered split** (`test_df = df.iloc[split_idx:]`). If `< 100` rows or `< 2` classes, marks `status="insufficient_data"` and inference cleanly falls back to deterministic coverage formula (`forecast_coverage_fallback`, line 229).
- **Observed Results:** `Precision=0.945`, `Recall=0.909`, `F1=0.927`, `PR-AUC=0.987` (measured live in `init_demo.py` and `395.4 ms` in isolated audit script). Persisted to `backend/models/lightgbm_risk_classifier.joblib`.
- **CRITICAL ML WEAKNESSES IN LIGHTGBM (`supply_brain.py:75-79, 223`):**
  1. **Synthesized Stock & Target Labels:** SQLite only records point-in-time current stock (`InventoryRecord.quantity_on_hand`) and 24 recent `StockMovement`s — **not daily historical stock levels**. Therefore, `_build_lightgbm_dataset` *synthesizes* historical inventory at checkpoint `t` (`cycle_coverage_days = rng.uniform(1.5, 22.0)`, `sim_stock = vel_21 * cycle_coverage_days`, `incoming = min_order_qty` w.p. `0.35`, `stockout_occurred = int((sim_stock + incoming*0.5) < future_window)`). Thus the classifier actually learns to recover that threshold inequality + random noise rather than real historical warehouse stockout patterns! That explains the unusually high `PR-AUC=0.987`.
  2. **Train-Serve Feature Skew (`historical_spike_rate`):** Training computes `np.mean(qtys[:idx] > (mean_q + 1.5 * std_q))`, whereas live inference (`line 223`) passes a hardcoded constant `0.12 if trend_direction == "increasing" else 0.06` instead of computing the SKU's actual historical spike rate.
  3. **Slight Future Approximation Skew:** Training uses `vel_21` as proxy for `forecast_velocity_7d`, whereas inference uses Prophet's `forecast_7d_demand / 7.0`.

#### Model 4: Isolation Forest Anomaly Detector
- **Algorithm & File:** `sklearn.ensemble.IsolationForest` (`n_estimators=120`) in `backend/app/services/supply_brain.py:237-385`.
- **Live Feature Vector per SKU (`lines 271-298`):** `[z_demand, mv_ratio, price_ratio]` computed from `DemandHistory` last-day z-score vs prior baseline, max absolute `StockMovement.quantity_delta / (3 * mean)`, and average `purchase_expense` ratio vs `30 * unit_cost`. Fits `IsolationForest(contamination=0.10)` directly on the current operational cross-section (`x_live`) and persists `isolation_forest_anomaly.joblib`.
- **CRITICAL ML WEAKNESSES IN ISOLATION FOREST (`supply_brain.py:244-258, 302-310`):**
  1. **Synthetic Evaluation Metrics Presented Beside Live Alerts:** Lines 245–258 create synthetic points (`normal_pts = rng.normal(...)`, `anomalous_pts = rng.uniform(...)`), score an independent `IsolationForest(contamination=0.02)` on them (`F1=0.923`), and save those synthetic Precision/Recall/F1 numbers in `AnomalyModelRun` — which `IntelligencePage.tsx:384-386` displays as `"F1=0.923 on labelled benchmark"`. It does not evaluate precision/recall against real labelled DB incidents.
  2. **Contamination Fixed at 10% + OR Rule Override:** Setting `contamination=0.10` forces ~10% of SKUs (`~5/50`) to be flagged regardless of whether anomalies actually occurred, combined with hard thresholds (`or z_d >= 2.6 or mv_r >= 2.2 or pr_r >= 1.45` at line 310), blending unsupervised scoring with rule-based triggers.
  3. **Duplicate Model Fit on Every Scan & Single Feature Set Across Warehouses:** Fitting `fit_predict` happens freshly on every `/anomalies/scan` call, and `z_demand` inspects only the very last day (`arr[-1]`) rather than multi-day anomalies.

#### Engine 5: SciPy MILP Decision Optimizer (Operations Research)
- **Solver & File:** `scipy.optimize.milp` (HiGHS solver) in `backend/app/services/optimizer_engine.py:12-224`.
- **Mathematical Formulation:** Decision variables `q_i` (integer order qty) and `z_i in {0, 1}` (binary order trigger) across all active SKUs needing replenishment (`recommended_reorder_qty > 0`).
  - **Objective:** Minimize `sum(-margin_i * (1 + 4 * stockout_prob_i) * q_i + 0.05 * unit_cost_i * z_i)`.
  - **Constraints:** Total spend `<= available_budget`, semi-continuous MOQ gating (`moq_i * z_i <= q_i <= min(recommended_qty_i, free_capacity_i) * z_i`).
- **Strength:** Genuinely consumes both Prophet-driven reorder targets and LightGBM `stockout_probability` weights to outperform naive sequential threshold buying under tight budgets (e.g., `₹49,995` spent across `3` high-risk SKUs on a `₹50,000` budget).

### 6.2 End-to-End ML Operational Trace & AI Removal Test

- **Operational Loop:** `DemandHistory` -> `forecaster.train_product_model` (Prophet `.joblib` + cached `ForecastPoint`) + `supply_brain.train_lightgbm_risk_model` (`LGBMClassifier`) -> `risk_engine.evaluate_inventory_risks` (coverage, `rack_color`, reorder qty) + `supply_brain.predict_stockout_probabilities` -> consumed by **3D Warehouse** (`/scene` rack colors + risk % badges), **Overview** (`Recommended Actions`), **SupplyFinance** (`expected_30d_purchase_cost`, `stockout_margin_at_risk`), **Optimizer Engine** (MILP weights), **SupplyFlow** (`Intelligent Replenishment`, `Budget Guardian`), and **Copilot** (`build_grounded_context`).
- **AI Removal Test (Disabling Prophet, LightGBM & Isolation Forest):**
  - *Stops Working / Degrades:* All forecasted charts & uncertainty bands disappear (`ForecastLineChart` shows empty/untrained banner); **LightGBM & Isolation Forest UI alerts** go empty; SupplyFlow `intel_detect_anomalies` produces zero alerts; **MILP risk urgency differentiation** collapses to deterministic coverage heuristics (`forecast_coverage_fallback`); **Core Value Proposition** ("AI-driven predictive warehouse OS") is severely diminished, reverting to a deterministic rule-based reorder calculator.
  - *Continues Unchanged:* Product CRUD, stock adjustments, CSV I/O, inbound/outbound order tracking, financial ledger, 3D scene rendering (falling back cleanly to 30-day average demand heuristics marked explicitly `heuristic_historical_average (model not trained)`), and manual workflows.
- **External LLM API Removal Test:** Zero operational impact (`100%` of forecasting, risk classification, anomaly scanning, MILP budgeting, workflow execution, 3D warehouse updates, and Copilot's 4 controlled tools + local grounded explainer continue working offline with no API key).

---

## 7. AI Assistant Audit (`CopilotDrawer.tsx`, `copilot_service.py`, `routers/copilot.py`)

- **Provider & Credential Storage (`copilot_service.py:17-67`):** Stores `api_endpoint` (default `https://api.openai.com/v1/chat/completions`), `model` (`gpt-4o-mini`), and `api_key` in **plaintext JSON** (`backend/data/copilot_config.json`, currently `api_key: ""`). Returns masked preview (`sk-1...abcd`) on `GET /api/copilot/config`. No secrets are exposed to frontend or logged in this audit.
- **Context Retrieval (`build_grounded_context`, lines 70–157):** Pulls live evaluated risks, LightGBM probabilities, financial overview, top 10 critical/approaching shortages, top 10 restock recommendations, increasing-trend Prophet outputs, excess items, and open anomaly alerts into a JSON payload injected into the OpenAI `system_prompt` (`temperature=0.2, max_tokens=600`) with strict grounding instructions (`"ONLY cite SKUs, numbers, and metrics present in the JSON context"`).
- **Controlled Tools (`_run_controlled_tool_if_matched`, lines 160–260):** Intercepts 4 specific user intents *before* calling any external LLM:
  1. *Budget MILP Optimization* (`"optimize ... budget / ₹..."`): Regex-extracts budget number (`50,000`) -> runs `optimize_purchasing_plan` -> returns formatted Markdown + `proposed_action` (`type: "run_replenishment_workflow"`).
  2. *Draft Workflow* (`"create/draft automation/workflow"`): Builds 6-node `"Morning Shortage & Budget Check"` DAG JSON -> returns preview + `proposed_action` (`type: "save_workflow_draft"`).
  3. *Anomaly Activity* (`"unusual/anomaly/spike"`): Reads or runs `run_anomaly_detection`.
  4. *Expense Reduction* (`"reduce expense/cost/spend"`): Reads `overstock_capital_exposure` and overstocked SKUs.
- **Permissions, Failures & Conversation State:**
  - Consequential actions never auto-execute in `ask_copilot`; UI displays a confirmation button (`Stage PO Drafts...` / `Confirm & Save Workflow`).
  - If external HTTP call fails (`httpx` timeout `25s` or HTTP error), catches exception and silently returns `_local_grounded_answer(question, ctx)` with notice.
  - **Weaknesses:** Tool matching relies on brittle English substring keywords (`"optimize"` + `"budget"`), external LLM mode bypasses controlled tools (no OpenAI function-calling schema), and chat turns are single-shot stateless (`conversation history` is neither stored in DB nor forwarded in `messages[]`).

---

## 8. Inventory & Logistics Audit

- **Entities & Propagation (`inventory_service.py`, `order_service.py`):**
  - `Product` (SKU unique index, category, `unit_weight_kg`, `unit_cost`, `selling_price`, `min_order_qty`, `min_stock_threshold`, `safety_stock`, FK `supplier_id`) <-> `InventoryRecord` (unique constraint per `(warehouse_id, aisle, rack, level, bin)`, `quantity_on_hand`, `quantity_reserved`, `max_capacity`, `is_active`).
  - Manual stock changes (`adjust_stock`) check `next_qty >= 0`, update `InventoryRecord`, and insert `StockMovement` in one SQLite commit. Deleting a product (`delete_product`) cascades to remove `InventoryRecord`, `StockMovement`, `DemandHistory`, `ForecastModelRun`, and `ForecastPoint`.
- **Order, Cargo & Financial Transaction Traces (`order_service.py`):**
  - **Trace A — Inbound Purchase Order:**
    1. `create_order_with_shipment` inserts `Order(direction="inbound", status="pending")`, `OrderItem` rows (`unit_weight_kg`), `Shipment` (`total_cargo_qty`, `total_weight_kg`, `dock_number`, `truck_code`), and—if `total_purchase_cost > 0`—a `FinancialTransaction(tx_type="committed_po", status="committed")` plus an `AuditLog` in **one atomic commit**.
    2. `update_order_status(status="delivered")` atomically transitions the `committed_po` transaction to `purchase_expense` (`status="completed"`), increments `InventoryRecord.quantity_on_hand` (or creates a default slot `D4-L1B1`), sets `Shipment.status="delivered"`, logs `StockMovement(movement_type="inbound")`, and logs `AuditLog`.
  - **Trace B — Outbound Customer Order:**
    1. Creation validates `(quantity_on_hand - quantity_reserved) >= requested`, increments `InventoryRecord.quantity_reserved`, creates `Order` + `Shipment`, and commits atomically (reserving stock immediately across Dashboard/3D Warehouse).
    2. Cancellation releases `quantity_reserved`; marking `delivered` decrements both `quantity_on_hand` and `quantity_reserved`, writes `StockMovement(outbound)`, and inserts `FinancialTransaction(tx_type="sales_revenue", status="completed")` per line item using `qty * product.selling_price`.
- **Audit Gaps Identified:**
  - *Duplicate Product Cost Update Bug (`InventoryPage.tsx:242-254`):* Product editing resets cost/price/MOQ to component defaults if unopened.
  - *Delete Product Foreign Key Hazard (`models.py`):* `Product` cascades `inventory_records`, `stock_movements`, `demand_history`, `forecast_runs`, **but** `OrderItem.product_id` (`nullable=False`, no cascade), `PurchaseOrderDraft.product_id`, `StockTransferRequest.product_id`, `FinancialTransaction.product_id`, and `AnomalyAlert.product_id` lack `ON DELETE CASCADE`/`SET NULL` -> deleting a seeded product that appears in an `OrderItem` or `PurchaseOrderDraft` will fail with SQLite `FOREIGN KEY constraint failed`!
  - *Concurrency / Race Condition (`order_service.py:40-52`):* Two simultaneous outbound requests in SQLite can read the same `available` balance before commit unless serialized by SQLite write locks (SQLite `BEGIN IMMEDIATE` is not explicitly invoked prior to the initial `SELECT`).

---

## 9. Finance & Money Management Audit (`finance_service.py`, `routers/finance.py`, `FinancePage.tsx`)

- **Capabilities Implemented:** `BudgetPeriod` management (`monthly`/`custom`, `INR`), separated expenditure tracking (`completed_expenditure` = settled `purchase_expense` + `operating_expense`, `committed_expenditure` = open `committed_po`), `sales_revenue` & `gross_profit`, live inventory valuation (cost + retail), product profitability margins, predictive 30d spend, `days_until_budget_exhaustion`, `overstock_capital_exposure`, `stockout_margin_at_risk`, MILP What-If optimizer, and transaction CSV import/export.
- **Overspend Prevention & Real vs Heuristic Values:**
  - **Approval Gate Protected (`workflow_engine.py:688-694`):** Approving staged `PurchaseOrderDraft` items explicitly checks `total_req <= available_budget` and raises `ValueError` if insufficient.
  - **Direct Order Creation Bypass Gap (`order_service.py:65-79`):** Manual `POST /api/orders` (`inbound`) records a `committed_po` transaction **without** checking whether `available_budget` covers the cost, allowing manual POs to push budget negative (`available_budget` clamped via `max(0.0, ...)`).
  - **Gross Profit Calculation Gap (`finance_service.py:105-113`):** Period `gross_profit` uses a **current unit cost ratio heuristic** (`amount * (prod.unit_cost / prod.selling_price)`, or `0.65` if `product_id` is null on manual CSV/revenue rows), not historical FIFO/WAC purchase ledger matching.
  - **Floating-Point Currency Storage:** Monetary fields (`amount`, `total_budget`, `unit_cost`, `selling_price`) use IEEE 754 `Float` rounded with `round(..., 2)` instead of fixed-precision `Numeric/DECIMAL` or integer paise.
  - **Critical Live Bug (`finance_service.py:158`):** `date.today() + timedelta(days=int(round(days_until_exhaustion)))` crashes with unhandled `OverflowError` on very large budgets / tiny daily spend rates (`1.819e12` currently in DB -> HTTP 500 across Finance/Overview/Optimizer/Copilot/Simulator).

---

## 10. Automation & Workflow Audit (`workflow_engine.py`, `routers/workflows.py`, `AutomationsPage.tsx`)

- **Architecture:** Safe, declarative 28-node engine (`VALID_NODE_TYPES` across `triggers` [6], `intelligence` [5], `logic` [5], `optimization` [4], `actions` [5], `approval` [3]). Zero `eval()`, zero arbitrary JS/Python execution. Prebuilt with **6 templates**: `intelligent-replenishment`, `budget-guardian`, `inventory-watchdog`, `supplier-intelligence`, `overstock-prevention`, `daily-warehouse-briefing`.
- **Graph Validation & Execution Engine:**
  - `validate_workflow_graph` enforces >=1 node, unique IDs, supported node types, >=1 trigger node, valid edge endpoints, and acyclicity via **Kahn's topological sort**.
  - `execute_workflow` supports `idempotency_key` deduplication, per-node 2-attempt retry wrapper, conditional branching via `_branch` (`"true"`/`"false"`), `waiting_approval` checkpoint pausing, `WorkflowNodeLog` persistence (duration ms + JSON summary), and failure rollback.
- **Visual Editor (`AutomationsPage.tsx`):** Interactive `@xyflow/react` canvas (`v13.1.0`) with custom `SupplyFlowNode` cards (`224px` width, 2-row wrapped template layout), drag/click node palette, `Auto-Arrange`, JSON config editor, duplicate, save, execute, and approval decision UI.
- **Audit Findings / Gaps:**
  1. **No Live Cron Scheduler Implemented:** Templates declare `schedule_cron` (`"0 8 * * *"`, `"*/30 * * * *"`), and Copilot drafts `"0 7 * * *"`, **but no APScheduler / asyncio loop / background cron thread exists anywhere in `backend/app/`**. Scheduled workflows only execute when manually triggered or via API calls (`POST /api/workflows/{id}/execute`).
  2. **Pausing Skips Downstream Branches Permanently (`workflow_engine.py:615-616`):** Hitting `paused_for_approval = True` immediately `break`s the BFS loop; approving later marks the approval node and execution `"completed"`, rather than resuming downstream post-approval nodes if a user builds nodes *after* an approval block.
  3. **Unused API Controls:** `/workflows/{id}/toggle` and `/workflows/executions/{id}/cancel` exist in FastAPI (`workflows.py:165-190`) without frontend buttons.


---

## 11. Backend & API Audit

All **52 routes** observed from `app.openapi()` in `backend/app/main.py`:

| Method | Route | Purpose | Key Parameters / Body | DB / ML Deps | Frontend Consumer | Status / Issues |
|---|---|---|---|---|---|---|
| `GET` | `/api/health` | Service health check | None | None | External / tunnel checks | Functional (`44ms`) |
| `GET` | `/api/dashboard/overview` | Overview briefing payload + auto-refresh check | `?warehouse_id` | SQLite + Risk + Prophet + LightGBM + Finance | `OverviewPage.tsx` | **Broken (`500`) under live extreme budget** (`OverflowError`); triggers bg ML refresh if `>24h` stale |
| `GET` | `/api/warehouses` | List warehouses & capacity % | None | SQLite `Warehouse`, `InventoryRecord` | `InventoryPage`, `QuickActionModals` | Functional |
| `GET` | `/api/warehouses/scene` | 3D warehouse racks, docks, trucks, risks & values | None | SQLite + Risk + LightGBM + Demand | `supplyStore.ts` (`WarehousePage`) | Functional (`147ms`, `56.9 KB` payload) |
| `GET` | `/api/warehouses/{id}/racks/{aisle}/{rack}` | Single rack detail lookup | Path params | SQLite + Risk + Demand | **None (unused)** | Functional; duplicate of `/scene` subset |
| `GET` | `/api/inventory` | Filtered inventory list | `?warehouse_id&category&status_color&search` | SQLite + `evaluate_inventory_risks` | `InventoryPage`, `QuickActionModals` | Functional (`82ms`) |
| `GET` | `/api/inventory/suppliers` | List suppliers | None | SQLite `Supplier` | `InventoryPage` | Functional |
| `POST` | `/api/inventory/products` | Create product + initial rack slot | JSON `ProductCreate` | SQLite write | `InventoryPage` | Functional (`23.7ms`) |
| `PATCH` | `/api/inventory/products/{id}` | Partial update product | Path `product_id`, JSON `ProductUpdate` | SQLite write | `InventoryPage` | Functional API; **frontend Edit bug resets cost/price/MOQ** |
| `DELETE` | `/api/inventory/products/{id}` | Delete product & cascades | Path `product_id` | SQLite delete | `InventoryPage` | **FK failure hazard** if SKU exists in `OrderItem` or `PurchaseOrderDraft` |
| `POST` | `/api/inventory/products/{id}/adjust` | Add/remove stock delta | Path `product_id`, JSON `StockAdjustmentRequest` | SQLite write + `StockMovement` | `QuickActionModals` | Functional |
| `POST` | `/api/inventory/products/{id}/assign-location` | Reassign SKU rack coordinates | Path `product_id`, JSON `LocationAssignRequest` | SQLite write | **None (unused in UI)** | Functional API; no UI button |
| `GET` | `/api/inventory/movements` | Stock movement audit ledger | `?warehouse_id&product_id&limit` | SQLite `StockMovement` | `InventoryPage` | Functional |
| `GET` | `/api/inventory/export.csv` | Export inventory CSV | None | SQLite read | `InventoryPage` | Functional |
| `POST` | `/api/inventory/import.csv` | Bulk upsert products/inventory CSV | `UploadFile` | SQLite write | `InventoryPage`, `OnboardingModal` | Functional |
| `GET` | `/api/orders` | List orders & shipments | `?warehouse_id&direction&status` | SQLite `Order`, `Shipment` | `InventoryPage` | Functional (`34ms`) |
| `POST` | `/api/orders` | Create inbound/outbound order & reserve/commit | JSON `OrderCreate` | SQLite write + `FinancialTransaction` | `QuickActionModals` | Functional; does not enforce budget ceiling on inbound |
| `PATCH` | `/api/orders/{id}/status` | Transition status (`delivered` updates stock & finance) | Path `order_id`, JSON `OrderStatusUpdate` | SQLite atomic write | `OverviewPage`, `InventoryPage` | Functional |
| `GET` | `/api/orders/report` | Aggregate cargo qty, weight & counts | `?warehouse_id` | SQLite read | **None (unused in UI)** | Functional |
| `GET` | `/api/finance/overview` | Budget, P&L, valuation & predictive spend | `?warehouse_id` | SQLite + Risk Engine | `FinancePage` | **Broken (`500` on OverflowError)** (`~52ms` when valid) |
| `POST` | `/api/finance/budget` | Create new active `BudgetPeriod` | JSON `BudgetInput` | SQLite write + `AuditLog` | `FinancePage` | Functional; **lacks upper-bound validation** (`gt=0` only) |
| `GET` | `/api/finance/transactions` | Financial transaction history | `?tx_type&limit` | SQLite read | `FinancePage` | Functional |
| `POST` | `/api/finance/transactions` | Record manual expense/revenue | JSON `TransactionInput` | SQLite write | `FinancePage` | Functional |
| `GET` | `/api/finance/profitability` | Per-SKU margins & retail values | None | SQLite read | `FinancePage` | Functional |
| `GET` | `/api/finance/po-drafts` | List SupplyFlow staged PO drafts | `?status` | SQLite `PurchaseOrderDraft` | `InventoryPage` | Functional |
| `GET` | `/api/finance/export.csv` | Export financial ledger CSV | None | SQLite read | `FinancePage` | Functional |
| `POST` | `/api/finance/import.csv` | Import financial transactions CSV | `UploadFile` | SQLite write | `FinancePage` | Functional |
| `GET` | `/api/ml/overview` | Dataset stats + per-SKU Prophet/GPU summary + jobs | None | SQLite + HW probe | `IntelligencePage` | Functional (`20ms`) |
| `POST` | `/api/ml/train` | Queue async Prophet or PyTorch GPU training job | JSON `TrainRequest`, `BackgroundTasks` | SQLite + `.joblib`/`.pt` + `BackgroundTasks` | `IntelligencePage` | Functional (Prophet); GPU requires global PyTorch |
| `GET` | `/api/ml/jobs/{job_id}` | Poll background training progress | Path `job_id` | SQLite `TrainingJob` | `IntelligencePage` | Functional |
| `GET` | `/api/ml/products/{id}/forecast` | Cached forecast points & metrics | Path `product_id` | SQLite `ForecastModelRun`, `ForecastPoint` | `IntelligencePage` | Functional |
| `GET` | `/api/ml/products/{id}/history` | Last 15 training runs for SKU | Path `product_id` | SQLite `ForecastModelRun` | **None (unused in UI)** | Functional |
| `GET` | `/api/ml/risks` | Inventory risks + LightGBM probabilities | `?warehouse_id` | SQLite + LightGBM | **None (unused in UI)** | Functional |
| `GET` | `/api/ml/forecast-winners` | Count SKUs where Prophet beats Baseline | None | SQLite read | `IntelligencePage` | Functional |
| `POST` | `/api/ml/risk/train` | Train LightGBM stockout classifier synchronously | None | SQLite + LightGBM `.joblib` | `IntelligencePage` | Functional |
| `GET` | `/api/ml/risk/summary` | Latest LightGBM run metrics & feature weights | None | SQLite `RiskModelRun` | `IntelligencePage` | Functional |
| `POST` | `/api/ml/anomalies/scan` | Run Isolation Forest scan & synthetic benchmark | None | SQLite + IsolationForest | `IntelligencePage` | Functional (`benchmark` is synthetic) |
| `GET` | `/api/ml/anomalies` | List alerts + latest benchmark run | `?status` | SQLite `AnomalyAlert` | `IntelligencePage` | Functional |
| `POST` | `/api/ml/anomalies/{id}/resolve` | Set alert status (`reviewed`/`dismissed`) | Path `alert_id`, `?status` | SQLite write | `IntelligencePage` | Functional |
| `GET` | `/api/ml/optimize` | SciPy MILP budget purchasing optimization | `?budget_limit&warehouse_id` | Finance + LightGBM + SciPy MILP | `FinancePage`, `IntelligencePage` | **Broken (`500` via `get_financial_overview` OverflowError)** (`~58ms` when valid) |
| `POST` | `/api/ml/demand/import.csv` | Upload custom daily demand CSV | `UploadFile`, `?replace_existing` | SQLite `DemandHistory` | `IntelligencePage` | Functional |
| `GET` / `PUT` `/api/copilot/config` | Read/save masked LLM endpoint, model, API key | JSON config | `copilot_config.json` | `IntelligencePage` | Functional (**plaintext storage**) |
| `POST` | `/api/copilot/query` | Ask SupplyOS Copilot / controlled tools | JSON `{question, warehouse_id}` | Context JSON + Tools + Optional `httpx` | `CopilotDrawer` | Calls `get_financial_overview` (inherits `500` on OverflowError) |
| `GET` | `/api/workflows/node-catalog` | Return 28 safe node schemas | None | Constant dict | `AutomationsPage` | Functional |
| `GET` / `POST` | `/api/workflows` | List / create validated workflow DAG | JSON `WorkflowSaveIn` | SQLite `Workflow` | `AutomationsPage` | Functional (`19ms`) |
| `PUT` | `/api/workflows/{id}` | Validate & update workflow DAG | Path `workflow_id`, `WorkflowSaveIn` | SQLite write | `AutomationsPage` | Functional |
| `POST` | `/api/workflows/{id}/duplicate` | Clone workflow | Path `workflow_id` | SQLite write | `AutomationsPage` | Functional |
| `POST` | `/api/workflows/{id}/toggle` | Toggle `is_active` boolean | Path `workflow_id` | SQLite write | **None (unused in UI)** | Functional |
| `POST` | `/api/workflows/{id}/execute` | Run workflow DAG & stage approvals | Path `workflow_id`, `WorkflowExecuteIn` | All engines + SQLite | `AutomationsPage`, `FinancePage`, `Copilot` | Functional (blocking synchronous request) |
| `GET` | `/api/workflows/executions` | List execution histories + node logs | `?workflow_id&limit` | SQLite `WorkflowExecution` | `AutomationsPage` | Functional |
| `POST` | `/api/workflows/executions/{id}/cancel` | Cancel running/waiting execution | Path `execution_id` | SQLite write | **None (unused in UI)** | Functional |
| `GET` | `/api/workflows/approvals` | List manager approval requests | `?status` | SQLite `ApprovalRequest` | `AutomationsPage` | Functional |
| `POST` | `/api/workflows/approvals/{id}/decide` | Approve or reject staged plan | Path `approval_id`, JSON `{approve}` | Orders + Finance + Transfers + Workflow | `OverviewPage`, `AutomationsPage` | Functional atomic execution |
| `GET` | `/api/system/status` | Init status, demo flag, trained count, HW | None | SQLite + `@lru_cache` probe | `supplyStore.ts` | Functional |
| `GET` | `/api/system/diagnostics` | DB table counts, sizes, model artifacts | None | SQLite + OS `stat()` | `IntelligencePage` | Functional (`19ms`) |
| `POST` | `/api/system/onboarding/warehouse` | Create custom warehouse during onboarding | JSON `WarehouseCreateSimple` | SQLite write | `OnboardingModal` | Functional |
| `POST` | `/api/system/demo/load` | Reset/seed demo data & train background ML | `?reset` | SQLite + `BackgroundTasks` | `OnboardingModal` | **Partial reset bug** (`seed.py:92-106`) |
| `POST` | `/api/system/fresh-start` | Delete all rows across 20 tables | None | SQLite delete | `OnboardingModal` | **FK deletion order hazard** (deletes `WorkflowExecution` before `WorkflowNodeLog`, `Order` before `OrderItem`) |
| `POST` | `/api/system/simulate` | Non-mutating 5-scenario disruption preview | JSON `ScenarioInput` | Finance + Risk + MILP | `IntelligencePage` | Functional (inherits `500` on `get_financial_overview`) |
| `POST` | `/api/system/demo/e2e-scenario` | Execute live 11-step E2E scenario Steps 1–8 | None | Demand + Prophet + LGBM + IsoForest + Flow + Finance | `IntelligencePage` | Functional (`~2.5s`) |

**Cross-Cutting API Observations:**
- **Authentication / Authorization:** Zero authentication, session middleware, RBAC, or CSRF tokens across all 52 endpoints. CORS restricts origins (`localhost:5173`, `127.0.0.1:5173`, `4173`) in dev, while static `/` serves single-origin without origin checks. Exposing via Cloudflare Quick Tunnel exposes unauthenticated write/delete/API-config endpoints publicly.
- **Background Tasks & Concurrency:** Prophet training (`/ml/train`, `/system/demo/load`, `/dashboard/overview`) uses FastAPI `BackgroundTasks` (in-process threadpool); however, **workflow execution** (`POST /workflows/{id}/execute`) and **LightGBM training** (`POST /ml/risk/train`) execute synchronously inside request threads. Unhandled Python exceptions (like `OverflowError`) leak generic `500 Internal Server Error` without a global exception handler.

---

## 12. Database Audit (`backend/app/models.py`, `backend/data/supplyos.db`)

SQLite operates in `WAL` mode with `PRAGMA foreign_keys=ON` (`database.py:11-16`). Current live `supplyos.db` footprint: `4,428 KB` DB (`4,534,272 bytes`) + `6,559,072 bytes` WAL + `32,768 bytes` SHM.

### 12.1 Complete Table Inventory (20 Tables)

| Table | Live Rows | Key Columns (`NOT NULL` noted) | Primary Key & Foreign Keys | Indexes / Uniques | Purpose & Modules |
|---|---:|---|---|---|---|
| `warehouses` | 3 | `code`, `name`, `city`, `country`, `capacity_units`, `storage_cost_per_unit`, `dock_count`, `is_active` | PK `id`; none | `ix_warehouses_code` (unique), `ix_warehouses_id` | Sites rendered in 3D & filters |
| `suppliers` | 6 | `code`, `name`, `contact_email`, `lead_time_days`, `reliability_score` | PK `id`; none | `ix_suppliers_code` (unique) | Lead time & restock partner info |
| `products` | 50 | `sku`, `name`, `category`, `unit_cost`, `selling_price`, `min_order_qty`, `min_stock_threshold`, `safety_stock`, `is_demo` | PK `id`; FK `supplier_id -> suppliers.id` | `ix_products_sku` (unique), `ix_products_category` | Master SKU catalog across all modules |
| `inventory_records` | 56 | `aisle`, `rack`, `level`, `bin`, `quantity_on_hand`, `quantity_reserved`, `max_capacity`, `is_active` | PK `id`; FKs `warehouse_id`, `product_id` (nullable) | Unique `(warehouse_id, aisle, rack, level, bin)` | Rack coordinates & live stock counts |
| `stock_movements` | 25 | `movement_type`, `quantity_delta`, `quantity_after`, `reference`, `notes` | PK `id`; FKs `warehouse_id`, `product_id`, `inventory_record_id` | 5 indexes (`warehouse_id`, `product_id`, `type`, `created_at`) | Immutable physical stock audit trail |
| `demand_history` | 18,250 | `date`, `quantity`, `source` (`demo`/`csv_import`/`e2e_surge`) | PK `id`; FKs `warehouse_id`, `product_id` | `idx_demand_product_date` + single cols | Time-series input for Prophet/PyTorch/LightGBM |
| `orders` | 12 | `order_number`, `direction`, `counterpart_name`, `status`, `priority`, `expected_date` | PK `id`; FKs `warehouse_id`, `supplier_id` | `ix_orders_order_number` (unique), status, direction | Inbound POs & outbound deliveries |
| `order_items` | 18 | `quantity`, `unit_weight_kg` | PK `id`; FKs `order_id`, `product_id` | `ix_order_items_order_id` | Order line items & weights |
| `shipments` | 12 | `shipment_number`, `carrier`, `dock_number`, `truck_code`, `total_cargo_qty`, `total_weight_kg`, `status`, `eta_date` | PK `id`; FK `order_id` (unique 1:1) | `ix_shipments_shipment_number` (unique) | 3D yard trucks, dock occupancy & ETA |
| `forecast_model_runs` | 51 | `model_type`, `status`, `train_rows`, `test_rows`, `mae`, `rmse`, `wape`, `baseline_*`, `trend_direction`, `artifact_path` | PK `id`; FK `product_id` | `ix_forecast_model_runs_product_id`, `trained_at` | Prophet/GPU model metrics & `.joblib` pointers |
| `forecast_points` | 3,060 | `date`, `kind` (`test_eval`/`forecast`), `actual`, `yhat`, `yhat_lower`, `yhat_upper`, `baseline_yhat` | PK `id`; FKs `run_id`, `product_id` | `idx_forecast_point_run_kind` | Cached evaluation & 30d forecasts |
| `training_jobs` | 6 | `id` (`VARCHAR(40)`), `status`, `total_products`, `completed_products`, `failed_products`, `message` | PK `id` | `sqlite_autoindex_training_jobs_1` | Async background job polling |
| `budget_periods` | 3 | `name`, `period_type`, `start_date`, `end_date`, `total_budget`, `currency`, `is_active` | PK `id`; none | `ix_budget_periods_id` | Monthly/custom SupplyFinance spend ceilings |
| `financial_transactions` | 17 | `tx_type`, `status`, `amount`, `currency`, `category`, `reference`, `tx_date` | PK `id`; FKs `warehouse_id`, `product_id`, `order_id` (all nullable) | 4 indexes (`tx_date`, `tx_type`, `status`) | Committed POs, expenses & sales ledger |
| `purchase_order_drafts` | 4 | `draft_number`, `quantity`, `unit_cost`, `total_cost`, `status`, `source`, `reason` | PK `id`; FKs `warehouse_id`, `product_id`, `supplier_id`, `approved_order_id` | `ix_purchase_order_drafts_draft_number` (unique) | MILP & SupplyFlow staged drafts |
| `stock_transfer_requests` | 0 | `transfer_number`, `quantity`, `status`, `reason` | PK `id`; FKs `from_warehouse_id`, `to_warehouse_id`, `product_id` | `ix_stock_transfer_requests_transfer_number` | Rebalancing transfers (unused when 0) |
| `risk_model_runs` | 2 | `model_type`, `status`, `train_rows`, `test_rows`, `precision`, `recall`, `f1`, `pr_auc`, `feature_importances_json` | PK `id`; none | `ix_risk_model_runs_id` | LightGBM run evaluation history |
| `anomaly_model_runs` | 1 | `model_type`, `status`, `samples_evaluated`, `anomalies_flagged`, `precision`, `recall`, `f1` | PK `id`; none | `ix_anomaly_model_runs_id` | Isolation Forest benchmark metrics |
| `anomaly_alerts` | 6 | `category`, `severity`, `anomaly_score`, `title`, `explanation`, `status`, `is_simulated` | PK `id`; FKs `warehouse_id`, `product_id` (nullable) | 4 indexes (`category`, `status`, `detected_at`) | Operational anomaly alerts UI |
| `workflows` | 6 | `slug`, `name`, `template_key`, `is_active`, `schedule_cron`, `trigger_type`, `nodes_json`, `edges_json` | PK `id`; none | `ix_workflows_slug` (unique) | Persistent SupplyFlow DAG definitions |
| `workflow_executions` | 2 | `trigger_source`, `idempotency_key`, `status`, `summary`, `context_json`, `error_message` | PK `id`; FK `workflow_id` | `workflow_id`, `status`, `idempotency_key` | Execution run records |
| `workflow_node_logs` | 14 | `node_id`, `node_label`, `node_category`, `status`, `output_summary`, `output_json`, `duration_ms` | PK `id`; FK `execution_id` | `ix_workflow_node_logs_execution_id` | Per-node execution trace |
| `approval_requests` | 2 | `approval_type`, `title`, `status`, `estimated_cost`, `payload_json`, `decided_at` | PK `id`; FK `workflow_execution_id` (nullable) | `ix_approval_requests_status` | Human approval gate queue |
| `audit_logs` | 6 | `actor`, `action`, `entity_type`, `entity_id`, `summary`, `details_json`, `created_at` | PK `id`; none | `action`, `created_at` | Cross-system audit timeline |

*(Count note: `24` physical SQLite tables total—20 operational/SupplyOS2 models plus `training_jobs`, `workflow_node_logs`, `approval_requests`, `audit_logs` counted individually in `sqlite_master`.)*

### 12.2 Entity-Relationship Diagram

```mermaid
erDiagram
    WAREHOUSES ||--o{ INVENTORY_RECORDS : holds
    SUPPLIERS ||--o{ PRODUCTS : supplies
    PRODUCTS ||--o{ INVENTORY_RECORDS : stored_in
    PRODUCTS ||--o{ DEMAND_HISTORY : records
    PRODUCTS ||--o{ FORECAST_MODEL_RUNS : evaluated_by
    FORECAST_MODEL_RUNS ||--o{ FORECAST_POINTS : caches
    WAREHOUSES ||--o{ ORDERS : receives_or_ships
    ORDERS ||--|| SHIPMENTS : tracked_by
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : ordered_in
    ORDERS ||--o{ FINANCIAL_TRANSACTIONS : settles
    WORKFLOWS ||--o{ WORKFLOW_EXECUTIONS : runs
    WORKFLOW_EXECUTIONS ||--o{ WORKFLOW_NODE_LOGS : logs
    WORKFLOW_EXECUTIONS ||--o{ APPROVAL_REQUESTS : pauses_at
    PRODUCTS ||--o{ PURCHASE_ORDER_DRAFTS : drafts
    ORDERS ||--o{ PURCHASE_ORDER_DRAFTS : converts_to
```

### 12.3 Schema & Migration Weaknesses
1. **Incomplete Manual Migration (`database.py:23-33`):** Only patches missing `selling_price` and `min_order_qty` onto `products` via `ALTER TABLE`. No Alembic migrations exist; future schema edits require manual migrations or DB resets.
2. **`fresh-start` Foreign Key Deletion Hazard (`routers/system.py:178-203`):** Deletes `Order` before `OrderItem` (Wait: ORM cascades on `Order.items` do NOT trigger cleanly when using bulk `db.query(Order).delete()`, which issues raw SQL `DELETE FROM orders`!) With `PRAGMA foreign_keys=ON` enabled, bulk `db.query(tbl).delete()` on `Order` fails if `OrderItem` rows weren't deleted first (`OrderItem` appears *omitted* from the deletion tuple in `fresh-start` line 179–200, and `WorkflowNodeLog`/`ForecastPoint` rely on cascade that bulk SQL `DELETE` bypasses!).
3. **Float Financial Precision & Check Constraints:** `amount` and `total_budget` use IEEE 754 `FLOAT` instead of fixed decimal (`Numeric(12,2)`), and DB lacks `CHECK (quantity_on_hand >= 0)` or `CHECK (amount > 0)` constraints.
4. **Persistence Across Restarts:** Confirmed working—SQLite WAL commits survive restarts cleanly (verified via two independent SQLAlchemy engines in our isolated test script).

---

## 13. Dataset & Demonstration Data Audit (`backend/app/seed.py`)

- **Origin & Reproducibility:** 100% deterministic synthetic generator seeded via `np.random.default_rng(42)` inside `seed_demo_database()`. Clearly labeled via `is_demo` column and `Demo Environment` UI pill.
- **Volume & Composition:**
  - `3` warehouses (`WH-SGP` Singapore, `WH-MUM` Mumbai West, `WH-SHA` Shah Alam Regional; total `37,000` unit capacity).
  - `6` suppliers (lead times `4–12` days, reliability `91.8%–98.1%`).
  - `50` products across `5` categories (`electronics` [12], `industrial` [12], `appliances` [10], `consumer` [10], `cold_chain` [6]), with `selling_price` generated cleanly as `1.38×–1.65× unit_cost`.
  - `18,250` `DemandHistory` rows (`365` daily rows × `50` SKUs, zero missing dates/NaNs). Demand signal combines base daily Poisson draws modulated by sinusoidal annual phase (`±25%`), weekday/weekend factors (`1.15` vs `0.65`), and 5 trend buckets (increasing `+35%`, mild decrease `-18%`, stable `+4%`).
  - **Engineered Inventory Regimes (`seed.py:211-228`):** `6` critical red stockouts (`<2d`), `7` yellow approaching shortages (`~7.5d`), `7` blue excess (`435–485` units / >85% rack), `30` healthy green, plus `6` grey inactive `Rack 4` slots (`56` slots total).
  - **Orders & Anomalies:** `12` orders (`6` inbound, `6` outbound), `17` financial transactions (including `1.95×` batch cost spike on `products[4]`), and `25` movements (including `-145` write-off spike `AUDIT-SPIKE-01` on `products[9]`).
- **Realism & Limitations:** Smooth sinusoidal + Poisson curves are clean and realistic enough for benchmarking seasonal Prophet vs weekday Moving-Average baselines; however, real business datasets exhibit holiday spikes, stockout-censored zero sales, and multi-warehouse demand splits per SKU (each demo product sits in only 1 warehouse). Also note `/demo/e2e-scenario` mutates the live DB (`ELEC-101` last 5 days overwritten + stock dropped `<=28` + active budget reset to keep `~₹25,000` remaining), whereas `/simulate` runs cleanly without DB writes.

---

## 14. Decision-Making Architecture

| Operational Decision | True Engine Mechanism | Classification | Source File & Line |
|---|---|---|---|
| **3D Rack Health Color (`current_inventory`)** | `coverage_days <= lead_time` + `min_stock_threshold` + `85%` capacity | Statistical forecast + Business rules + Thresholds | `risk_engine.py:18-51` |
| **3D Rack Shortages Mode** | `max(stockout_probability >= 65% / >= 30%)` | **Trained LightGBM** (hybridized with `rack_color`) | `geometry.ts:37-42` |
| **Predicted 7d / 30d Demand** | `sum(ForecastPoint.yhat[:7/:30])` (or 30d hist avg if untrained) | **Trained ML (Prophet)** + Fallback heuristic | `risk_engine.py:140-150` |
| **Stockout Risk Probability** | `LGBMClassifier.predict_proba` (or `1 - cov/(2*lead_time)` fallback) | **Trained ML (on synthetic stock labels)** | `supply_brain.py:214-233` |
| **Replenishment Quantity (`recommended_qty`)** | `round(avg_daily*21) + safety_stock + avg_daily*lead_time - (available + incoming)` | Forecast-driven heuristic rule | `risk_engine.py:179-182` |
| **Budget-Constrained Purchase Plan** | Maximize `sum(margin * (1 + 4*prob) * q_i)` s.t. budget, MOQ, capacity | **SciPy HiGHS MILP (ML-weighted OR)** | `optimizer_engine.py:46-140` |
| **Supplier Selection** | Fixed 1:1 `product.supplier_id` foreign key | Manual DB assignment | `models.py:56` |
| **Warehouse Transfer Plan** | First `"blue"` SKU -> first `"red"/"yellow"` SKU if warehouses differ (`qty=10..30`) | **Simple Rule Heuristic** (does NOT check matching SKU!) | `workflow_engine.py:366-382` |
| **Anomaly Alerts** | `IsolationForest(contamination=0.10)` OR hard z-score/ratio rules (`z>=2.6`, `mv>=2.2`, `pr>=1.45`) | **Hybrid Unsupervised ML + Rules** | `supply_brain.py:302-310` |

*(Important Finding at row 8 above: Look at `opt_recommend_transfers` in `workflow_engine.py:370-380`: it picks `blue_items[0]` from warehouse A and `red_items[0]` from warehouse B and proposes transferring **`src["product_id"]` (the overstocked SKU!) to warehouse B**, even though warehouse B has a shortage of a DIFFERENT SKU `dst["product_id"]`!)*

```mermaid
flowchart TD
    DATA["SQLite Operational State\n(Inventory, Orders, Demand, Budget)"] --> PROPHET["Prophet Forecaster\n(30d Forecast + Trend)"]
    DATA --> LGBM["LightGBM Classifier\n(Stockout Probabilities)"]
    DATA --> ISO["Isolation Forest\n(Operational Anomalies)"]
    PROPHET --> RISK["Risk Engine\n(Coverage, Thresholds, Desired Qty)"]
    LGBM & RISK & DATA --> MILP["SciPy MILP Optimizer\n(Budget & Margin Allocation)"]
    MILP & ISO & DATA --> FLOW["SupplyFlow DAG Engine\n(Rules, Branching, PO Drafts)"]
    FLOW --> GATE["Human Approval Gate\n(Approve / Reject)"]
    GATE -- Approve --> EXEC["Atomic SQLite Writes\n(Inbound Orders, Committed Budget, Stock, Audit)"]
```

**System Classification Verdict:** SupplyOS genuinely **observes, predicts, mathematically decides, stages proposals, and executes upon explicit human approval** — going substantially beyond passive CRUD dashboards, despite localized heuristic spots (transfers, order-level COGS, LightGBM synthetic training stock).


---

## 15. Performance and Hardware Requirements

All measurements taken natively on Windows 11 (`python 3.12.14` CPU-only `.venv`, Vite 6 production build served by Uvicorn `0.56.0`):

| Metric | Observed Measurement / Value | Source / Condition |
|---|---|---|
| **Frontend Bundle Size (`frontend/dist`)** | Total `~1,587 KB` uncompressed JS/CSS (`three-vendor` `1,096.71 KB` / `312.49 KB` gzip, `AutomationsPage` `266.45 KB` + `14.85 KB` CSS, core entry `index` `50.81 KB` + `10.08 KB` CSS) | Observed Vite `dist` directory (`pnpm run build`: `6.68s`) |
| **Storage Footprint** | SQLite `supplyos.db` `4,428 KB` (`+6.4 MB` WAL); `53` persisted `.joblib`/model artifacts = `1,110.9 KB` (`~1.1 MB`) | Measured via PowerShell `Get-ChildItem` |
| **Backend Process RAM** | Uvicorn parent `6.4 MB` WS; worker Python process `107.4 MB` WorkingSet (`935.2 MB` PrivateMemory virtual peak during ML imports/runs) | Measured via `Get-Process` on live Uvicorn |
| **Prophet CPU Training Speed** | Full 50 SKUs (`18,250` rows, holdout + refit): **`18.4s`** (`~0.37s/SKU` batch); single SKU `ELEC-101` in isolated audit: **`1,259.7 ms`** | Measured live in `init_demo.py` & audit script |
| **LightGBM Risk Classifier Training** | **`395.4 ms`** (`100+` sliding windows, 80/20 split + full refit) | Measured in isolated audit script |
| **SQLite + API Response Latency** | `/api/health`: `44ms`; `/api/ml/overview`: `20ms`; `/api/workflows`: `19ms`; `/api/system/diagnostics`: `19ms`; `/api/orders`: `34ms`; `/api/finance/overview` (normal): `52ms`; `/api/ml/optimize`: `58ms`; `/api/inventory`: `82ms`; `/api/warehouses/scene`: `147ms` (`56.9 KB`) | Measured sequentially against `http://127.0.0.1:8000` (prior to/around OverflowError check) |
| **3D Scene Efficiency** | Batched `<instancedMesh>` (`InstancedParts.tsx`), `<Canvas frameloop="demand" dpr={[1, 1.5]}>`, static shadow map caching (`gl.shadowMap.autoUpdate = false`), plus optional lightweight **2D List** fallback | Source-verified in `WarehouseScene.tsx` |
| **4 GB / 8 GB Laptop Suitability** | **Well-suited on 8 GB** (~`107 MB` backend RSS + cached `frameloop="demand"` 3D UI). **Acceptable on 4 GB** if avoiding simultaneous Prophet retraining (`~300–500 MB` brief Stan peak) alongside heavy Chrome tabs; lazy chunk splitting prevents loading Three.js or React Flow unless those tabs open. | Estimated from measured process footprint & Vite chunk split |
| **GPU Dependencies** | **None required.** Prophet, LightGBM, Isolation Forest, and SciPy HiGHS run 100% on CPU. Optional CUDA acceleration activates only if external PyTorch runtime is discovered on PATH (`gpu_forecaster.py`). | Observed (`torch=NOT_INSTALLED` in `.venv`) |

---

## 16. Code Quality and Reliability

- **Architecture & Modularity:** Clean separation between FastAPI routers (`backend/app/routers/*`), domain services (`backend/app/services/*`), ORM models (`models.py`), and React Zustand store + lazy-loaded route pages (`frontend/src/*`).
- **Observed Code Quality Strengths:**
  - Consistent use of SQLAlchemy context-managed sessions (`get_db`), parameterized ORM queries (no raw SQL string interpolation anywhere), and Pydantic v2 payload validation on request bodies.
  - Explicit separation of local deterministic inference from external LLM formatting.
- **High-Priority Issues & Technical Debt (Exact References):**
  1. **Unhandled Date Overflow (`backend/app/services/finance_service.py:158`):** `date.today() + timedelta(days=int(round(days_until_exhaustion)))` crashes the entire process endpoint response with `500 OverflowError` when budget is large (`BudgetInput.total_budget` has `gt=0` with no upper cap in `routers/finance.py:24`).
  2. **Broken Edit Hydration (`frontend/src/pages/InventoryPage.tsx:242-254`):** Clicking `Edit` does not copy `unit_cost`, `selling_price`, or `min_order_qty` (nor are they included in `/api/inventory` `InventoryItem` response cleanly without looking up profitability), silently resetting product prices when edited!
  3. **FK Delete Failure on Products (`backend/app/models.py` + `inventory_service.py:172-177`) & `fresh-start` (`routers/system.py:178-203`):** `PRAGMA foreign_keys=ON` blocks deleting any product referenced in `order_items` or `purchase_order_drafts`, and `fresh-start` calls bulk `db.query(Order).delete()` before removing `OrderItem` (omitted from tuple!).
  4. **Warehouse Transfer Logic Bug (`backend/app/services/workflow_engine.py:365-382`):** `opt_recommend_transfers` pairs the first `"blue"` SKU with the first `"red"` SKU across warehouses and schedules moving the `"blue"` SKU even when the shortages are for a different product ID.
  5. **UI Component Monoliths & Tight Coupling:** `AutomationsPage.tsx` (`686` lines), `FinancePage.tsx` (`497` lines), `IntelligencePage.tsx` (`491` lines), and `workflow_engine.py` (`719` lines) mix state/modals/forms in single files.
  6. **Duplication & Serialization Consistency:** `evaluate_inventory_risks(db)` runs redundantly inside multiple endpoints per page load (e.g., `/dashboard/overview` calls `predict_stockout_probabilities` AND `get_financial_overview`, which calls `evaluate_inventory_risks` a second time; `/api/warehouses/scene` runs a `func.sum(DemandHistory)` + risks every poll). `frontend/src/pages/IntelligencePage.tsx:88-90` omits `dataVersion` from its initial `useEffect`, leaving stale ML counts if returning from Inventory/Overview.
  7. **Configuration & Security:** Zero authentication across all write endpoints; OpenAI API key stored unencrypted in `backend/data/copilot_config.json`; FastAPI dev CORS list omits tunnel domains unless served single-origin on port `8000`.
  8. **Dead / Unused Assets & Code:** `api/orders/report`, `api/inventory/products/{id}/assign-location`, `api/ml/risks`, `api/ml/products/{id}/history`, `api/workflows/{id}/toggle`, `api/workflows/executions/{id}/cancel`, and `api/warehouses/{id}/racks/{aisle}/{rack}` have no frontend callers. Also `stock_transfer_requests` is effectively unreachable manually.

---

## 17. Testing and Verification

### 17.1 Automated `pytest` Suite Run
- **Command:** `Set-Location "c:\Users\ashil\AI-Projects\SupplyOS\backend"; .venv\Scripts\pytest.exe -v`
- **Result:** **`12 passed, 0 failed, 0 skipped`** (`13` deprecation warnings from `starlette.testclient`/`prophet` pandas `inplace` usage) in **`38.68s`** (isolated `test_db` fixture via `tests/conftest.py`).
- **Passing Tests Observed:**
  - `tests/test_api.py`: `test_api_endpoints_end_to_end`
  - `tests/test_inventory_and_orders.py`: `test_seed_counts`, `test_product_crud_and_stock_adjustment`, `test_csv_export_and_import`, `test_order_delivery_updates_inventory_atomically`
  - `tests/test_ml_engine.py`: `test_prophet_chronological_training_and_persistence`, `test_insufficient_data_produces_warning_not_fake_metrics`, `test_gpu_pytorch_forecaster_chronological_training` (**Note:** returns early cleanly if no external PyTorch executable is found)
  - `tests/test_supplyos2.py`: `test_supply_finance_and_milp_optimizer`, `test_lightgbm_and_isolation_forest`, `test_workflow_validation_and_approval_execution`, `test_mandatory_11_step_e2e_scenario_and_copilot_tools`

### 17.2 Isolated 12-Workflow Audit Verification Script (Temp SQLite DB)
All 12 core audit scenarios executed against a fresh disposable temp SQLite database:
1. **Product creation (`AUD-901`):** PASS (`id=51`, `23.7 ms`)
2. **Stock receiving (`+25` units):** PASS (`40 -> 65`)
3. **Customer order completion (`15` outbound units):** PASS (`status="delivered"`, `on_hand=50`, `available=50`)
4. **Inventory synchronization:** PASS (`list_inventory_enriched` reflects exact post-delivery quantities)
5. **Demand forecasting (Prophet on `ELEC-101`):** PASS (`status="trained"`, `WAPE=26.61%`, `1,259.7 ms`)
6. **Stockout prediction (LightGBM):** PASS (`F1=0.927`, `PR-AUC=0.987`, `395.4 ms`)
7. **Purchase recommendation (SciPy MILP @ `₹50,000`):** PASS (`3` items funded totaling `₹49,995.0`)
8. **Budget modification (`₹95,000`):** PASS (`BudgetPeriod` persisted & active)
9. **Financial transaction (`₹1,500`):** PASS (`tx=19`, committed+completed exceeded ₹95k -> `available_budget=0.0`)
10. **Automation execution (`intelligent-replenishment`):** PASS (`completed`, `7` node logs)
11. **AI Copilot (`"Optimize purchases using a budget of 50000"`):** PASS (`model_used="supplyos-controlled-tools"`, `proposed_action=True`)
12. **Restart / Engine Persistence:** PASS (`AUD-901` and `95000.0` active budget verified from fresh `create_engine` + `Session`)

### 17.3 Missing Test Coverage & Unverified Paths
- Zero automated frontend unit/component tests (only `tsc --noEmit` + Vite build + manual/browser audit).
- Zero tests covering `OverflowError` on large budgets (`finance_service.py:158`), `fresh-start` FK deletion order (`system.py:178-203`), or deleting a product referenced by existing orders.
- Live server verification observed **HTTP 500** on `/api/finance/overview`, `/api/dashboard/overview`, and `/api/ml/optimize` due to active `budget_periods` row `id=3` (`1.819e12`) in `backend/data/supplyos.db`. Live browser screenshots ([01..14](file:///c:/Users/ashil/AI-Projects/SupplyOS/audit/screenshots/)) were captured prior to that extreme budget input / immediately after SupplyFlow fix; post-OverflowError endpoints (`/api/warehouses/scene`, `/api/inventory`, `/api/orders`, `/api/ml/overview`, `/api/workflows`, `/api/system/diagnostics`) continue returning `200 OK`.

---

## 18. Academic Project Assessment (BCA Final-Year Data Science)

- **Strengths & Genuine Contributions:**
  - Solves a clear business problem (static reactive warehouse tables -> integrated predictive + budget-constrained + visual 3D digital twin).
  - Demonstrates disciplined **time-series leakage prevention** (chronological split before full refit), genuine **Prophet seasonality tuning** (`fourier_order=2` vs default 10), **baseline benchmarking** (weekday Moving-Average with MAE/RMSE/WAPE), graceful handling of sparse series (`< 30` days warning), and **Operations Research integration** (`scipy.optimize.milp` bridging ML predictions to constrained financial decisions).
  - Strong full-stack software engineering (FastAPI, SQLite WAL, React 19, Three.js instancing, React Flow) with crisp dark-command visual presentation suitable for live project demos and viva walkthroughs.
- **Superficial / Viva-Sensitive Areas to Acknowledge Honestly:**
  - *Synthesized Stock Labels in LightGBM:* Because `DemandHistory` has no historical inventory balance series, `_build_lightgbm_dataset` simulates synthetic stock ratios/labels. A sharp examiner will spot why `PR-AUC=0.987` is high and why `historical_spike_rate` differs between training and inference.
  - *Synthetic Anomaly Benchmark Metrics:* `F1=0.923` in `AnomalyModelRun` evaluates a synthetic normal/uniform testbed rather than labelled DB ground truth.
  - *Cron Field Without Scheduler:* `schedule_cron` badges imply background scheduling that currently requires manual trigger or external OS cron.
- **Viva Readiness:** High, **provided** the student transparently frames synthetic LightGBM training stock as bootstrap data due to single-snapshot DB constraints, fixes the `OverflowError` bug prior to demo day, and avoids claiming real-world production anomaly F1 without real anomaly labels.

---

## 19. Prioritized Improvement Opportunities

| Priority | Recommendation | User Impact | Academic Impact | Complexity | Dependencies & Notes |
|---|---|---|---|---|---|
| **P0 (Critical Bug)** | Cap `days_until_exhaustion` / validate `BudgetInput.total_budget <= 1e9` (`finance_service.py:158`, `routers/finance.py:24`) and wrap exhaustion date math safely | High (prevents total app crash) | Low | Trivial (`<1h`) | Zero external deps |
| **P0 (Data Bug)** | Hydrate `unit_cost`, `selling_price`, `min_order_qty` when editing products (`InventoryPage.tsx:242-254`) and expose those fields in `/api/inventory` | High (prevents silent price corruption) | Low | Trivial (`<1h`) | Add fields to `list_inventory_enriched` |
| **P0 (Data Integrity)** | Fix `seed_demo_database(force_reset=True)` & `/system/fresh-start` table cleanup order (`OrderItem`, `WorkflowNodeLog`, `BudgetPeriod`, etc.) and handle FK deletes on products (`models.py`) | High (clean resets & safe deletes) | Low | Small (`2h`) | Test with `PRAGMA foreign_keys=ON` |
| **P1 (ML Rigor)** | Fix LightGBM train-serve skew on `historical_spike_rate` (`supply_brain.py:223`), and clearly label Isolation Forest synthetic benchmark metrics separately from live alerts in UI | Medium | **High** (eliminates ML critique in viva) | Small (`2–3h`) | Update `IntelligencePage.tsx` label + `supply_brain.py` |
| **P1 (ML Authenticity)** | Record daily `InventorySnapshot` during seeding/operations so LightGBM can eventually train on genuine historical stock balances rather than synthetic coverage draws | Medium | **High** | Medium (`4–6h`) | Requires new `inventory_snapshots` table or backfilled stock simulation trace |
| **P1 (Automation)** | Add lightweight Python `asyncio` scheduler task in FastAPI lifespan (or `APScheduler`) to fire active workflows matching `schedule_cron`, and fix `opt_recommend_transfers` to match same SKU across warehouses | High | Medium | Medium (`4–6h`) | Fix `workflow_engine.py:366-382` |
| **P2 (Security & Concurrency)** | Add optional single-user PIN/bearer auth lock (especially when tunneled via Cloudflare), `hash`/env secret for Copilot key, global FastAPI JSON exception handler, and `Numeric(12,2)` for currency | High (if exposed remotely) | Low | Medium (`4–8h`) | Keep offline zero-login option for local dev if desired |
| **P2 (UX & Perf)** | Add `dataVersion` refresh to `IntelligencePage.tsx`, debounce Finance budget numeric input, wire `/assign-location` UI modal in Inventory, and deduplicate `evaluate_inventory_risks` calls inside `/dashboard/overview` | Medium | Low | Small (`3h`) | Zero deps |
| **P3 (Preserve / Do Not Over-Engineer)** | **Preserve** Prophet `fourier_order=2`, MILP optimizer, `@xyflow/react` approval gates, and instanced 3D scene (`2D List` fallback). **Avoid** adding Redis, Docker, Celery, multi-tenant RBAC, or live GPS telemetry. | High | High | — | Aligns with student-laptop scope |

---

## 20. Final Assessment

### 20.1 Evidence-Based Rubric Scores (`0–10`)

| Dimension | Score | Evidence-Based Justification |
|---|---:|---|
| **UI Visual Quality** | **8.5 / 10** | Cohesive dark industrial slate + amber design system (`index.css`), crisp 3D isometric warehouse (`02_warehouse_3d_scene.png`), clean 2-row SupplyFlow React Flow canvas (`09_automations_supplyflow_editor.png`), and clean Markdown Copilot bubbles (`14_ai_copilot_drawer.png`). |
| **UX Simplicity** | **7.5 / 10** | Strong plain-language Overview & Rack inspector translations (`"This product may run out in..."`) and 2-click templates; loses points for hidden `Edit` pricing bug, missing mobile footer `<=760px`, and lack of URL routing/undo for deletes. |
| **Functional Completeness** | **7.5 / 10** | Almost every workflow works end to end across SQLite, 3D scene, MILP, SupplyFlow, and Copilot, penalized heavily by the live `OverflowError` 500 crash (`finance_service.py:158`), absent cron daemon, and broken `fresh-start`/reset table ordering. |
| **ML Depth** | **6.5 / 10** | Genuine Prophet chronological split + tuned yearly harmonics + baseline comparison (`41/50` wins), optional PyTorch residual net (`gpu_worker.py`), LightGBM, and Isolation Forest—penalized because LightGBM trains on synthetic stock states and Isolation Forest F1 evaluates a synthetic Gaussian dataset. |
| **ML Integration** | **8.5 / 10** | ML outputs actively flow into 3D rack risk/color modes, financial shortfall forecasts, SciPy MILP optimization weights, workflow branching conditions, PO drafts, and Copilot tools rather than sitting isolated in static charts. |
| **Automation Capability** | **7.5 / 10** | Real `@xyflow/react` visual graph editor with Kahn DAG validation, conditional branching, retries, logs, and mandatory human approval checkpoints cleanly committing POs; loses points for unimplemented background `schedule_cron` execution and cross-SKU transfer bug. |
| **Financial Intelligence** | **7.0 / 10** | Clear separation of committed POs vs completed spend, valuation, predictive exhaustion & stockout margin at risk, CSV ledger I/O, and HiGHS MILP budget optimizer—penalized by live `OverflowError` bug, unvalidated direct-order overspending, and current-ratio COGS heuristic. |
| **Originality** | **8.5 / 10** | Rare and compelling synthesis of an instanced 3D warehouse digital twin, mathematical MILP budgeting, ML forecasting, and an n8n-style visual DAG engine with approval gates built locally on SQLite. |
| **Real-World Usefulness** | **7.0 / 10** | Immediately usable conceptually for small warehouses once P0 bugs (`OverflowError`, edit hydration, FK deletes, optional auth lock) are resolved and live stock history accumulates cleanly. |
| **Code Quality** | **7.0 / 10** | Clean service/router split, parameterized ORM, good Pydantic validation on endpoints; dragged down by `680–720` line frontend/workflow monoliths, duplicate `evaluate_inventory_risks` passes, incomplete `force_reset`, and unauthenticated routes. |
| **Performance** | **8.5 / 10** | Lightweight (`107 MB` backend WS, `19–147 ms` healthy REST endpoints, `18.4s` 50-SKU Prophet retrain, `395 ms` LightGBM, instanced 3D rendering on demand, code-split frontend chunks). |
| **Academic Relevance** | **8.5 / 10** | Ideal BCA final-year Data Science showcase featuring proper chronological train-test splitting, multiple model families + Operations Research comparison (`MILP vs Fixed Threshold`), and explicit missing-data guards. |
| **Presentation Readiness** | **8.0 / 10** | Dedicated 11-step E2E demo button, isolated simulator, clean screenshots, architecture/ML docs—needs the P0 live `OverflowError` bug cleared before live defense/demo. |

### 20.2 Concluding Synthesis

- **What SupplyOS Actually Is Today:** An impressive, genuinely integrated local-first **Warehouse Operating System** uniting interactive 3D spatial twin operations, time-series ML forecasting, mixed-integer purchasing optimization, financial ledger tracking, and visual DAG automations with human-in-the-loop approvals.
- **Strongest Feature:** The closed-loop integration connecting **Prophet + LightGBM + SciPy MILP + SupplyFlow Approvals + 6-Mode 3D Warehouse**—where a demand spike propagates mathematically through risk scoring, 3D rack colors, budget crunch detection, optimal PO prioritization, and atomic order/financial execution.
- **Biggest Weakness:** Fragility at boundary/edge conditions caused by unguarded validation & synthetic shortcuts—specifically the **live `500 OverflowError`** on extreme budgets (`finance_service.py:158`), **synthesized stock labels** in LightGBM training (`supply_brain.py:76-79`), and incomplete reset/delete cascades.
- **Is ML Central to the Product?** **Yes** for predictive replenishment, 3D Shortages mode, MILP optimization weighting, and budget shortfall alerts (with manual inventory/order CRUD surviving cleanly via heuristic fallbacks if ML is disabled).
- **Is It Usable by Ordinary Users?** **Mostly yes** for daily operations (`Overview` briefing, `QuickStock`/`QuickOrder` modals, 2-click templates, plain-English shelf cards), once the 3 P0 CRUD/finance bugs are patched.
- **Top 5 Most Important Improvements:**
  1. Clamp `days_until_exhaustion` / cap `total_budget` (`finance_service.py:158`) so endpoints cannot 500.
  2. Fix `InventoryPage.tsx` `Edit` modal state hydration + `fresh-start`/`force_reset` FK deletion ordering & product cascade deletes.
  3. Eliminate LightGBM `historical_spike_rate` train-serve skew (`supply_brain.py:223`) and add daily stock snapshot tracking so risk training reflects real inventory history.
  4. Separate Isolation Forest synthetic benchmark telemetry clearly from real operational alert metrics (`supply_brain.py:244-258`), and fix `opt_recommend_transfers` to balance matching SKUs across warehouses.
  5. Wire a lightweight background `asyncio` scheduler for `schedule_cron` workflows and add optional single-tenant access control when tunneled publicly.
- **Recommended Architectural Direction:** Keep the exact lean local-first monolith (FastAPI + SQLite WAL + React/Three.js/React Flow—no Docker/microservices). Focus exclusively on hardening boundaries, closing the P0 bugs, aligning ML train-serve parity, and adding lightweight automated UI/regression tests for edge inputs.
