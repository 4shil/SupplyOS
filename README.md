# SupplyOS 3.0 — Reliability, Autopilot & AI-Driven Warehouse OS

**SupplyOS 3.0** is an integrated local-first warehouse, inventory, operational finance, and automation operating system powered by **SupplyBrain** (Prophet, LightGBM, Isolation Forest, SciPy MILP), **SupplyFlow** (React Flow visual DAG editor + persistent scheduler + human-in-the-loop approvals), **SupplyOS Autopilot**, and a **6-mode interactive Three.js 3D warehouse twin**.

Designed for **ordinary warehouse teams and shop owners** with plain-language daily task priorities and human-in-the-loop approvals, while running 100% locally on student laptops (Windows 11, 4–8 GB RAM, CPU-only by default with optional CUDA PyTorch acceleration).

---

## Screenshots & UI Reference

| Overview & Daily Briefing | 3D Warehouse Digital Twin |
| :---: | :---: |
| ![Overview Briefing](audit/screenshots/01_overview_briefing.png) | ![3D Warehouse Scene](audit/screenshots/02_warehouse_3d_scene.png) |

| 3D Rack Inspector | 2D List Fallback |
| :---: | :---: |
| ![3D Rack Inspector](audit/screenshots/03_warehouse_3d_inspector.png) | ![2D Fallback](audit/screenshots/04_warehouse_2d_fallback.png) |

| Inventory Management | Finance & MILP Optimizer |
| :---: | :---: |
| ![Inventory Products](audit/screenshots/05_inventory_products.png) | ![Finance MILP Optimizer](audit/screenshots/07_finance_milp_optimizer.png) |

| SupplyFlow Visual Editor | AI Copilot Drawer |
| :---: | :---: |
| ![SupplyFlow Editor](audit/screenshots/09_automations_supplyflow_editor.png) | ![AI Copilot Drawer](audit/screenshots/14_ai_copilot_drawer.png) |

> **Note:** These reference captures come from `audit/screenshots/` (full set of 14 views available there, including Finance Overview, Automations Templates, Intelligence Simulator, E2E Demo, and Model Evaluation).

---

## Primary Navigation (6 Sections + Context-Aware AI Copilot)

1. **Overview — Hero Landing & Daily Operational Task Inbox**
   - Clean, high-contrast **Wise-inspired light theme** (crisp white, soft sage bands, deep forest green `#163300`, and electric lime `#9FE870` accents) with `Archivo Black` display headings and `Inter` UI typography, accessed via a horizontal pill **`TopNav`** bar.
   - Opens with a centered **Hero Section** displaying live warehouse metrics and quick pill CTAs (*Receive stock*, *Open 3D warehouse*), followed by a 4-card snapshot band, forest-green **Autopilot Control Band**, daily task inbox, and a 3-card capability bento grid.
   - Prioritizes **What needs attention now**, **Decisions prepared by Autopilot & Workflows**, **Expected consequences**, **Upcoming deliveries**, and **Recent automated team activity**.

2. **Warehouse — Intelligent 3D Digital Twin**
   - Isometric orthographic Three.js / React Three Fiber scene connected live to SQLite inventory, ML predictions, staged PO drafts, and financial valuations.
   - **Left-Side Vertical Control Panel:** Docked sidebar (*Search*, *Location*, *Visualization Mode*, *3D / 2D List*, *Sync Scene*, *Shelf Status Filter*) giving the 3D canvas 100% vertical viewport height with wide default camera framing.
   - **6 Selectable Visualization Modes:** Current Inventory Health, Predicted Stock Shortages, Overstock Risk, Demand Intensity, Inventory Value (`₹`), and Recommended Stock Movements.
   - **Procedural PBR Textures (Zero External Assets):** Lightweight Canvas-generated `concrete`, `metal`, `cardboard`, `wood`, and `asphalt` materials batched through instanced rendering for crisp surface detail on low-RAM laptops.
   - **Purposeful Dynamic 3D Zones:** Auto-hiding **Operations Control Office**, **Packing & QC Station** with gravity roller conveyor, **Outbound Staging & Forklift Charging Bay**, live dock staging pallets (`inbound` green / `outbound` blue), active electric forklift aligned to urgent racks, critical red floor halos, dock overhang canopy, and steel pilasters.
   - Includes **SKU / Product Search** with smooth automatic camera glide onto the matching rack, inline **Autopilot PO Draft Previews** (`+qty` stock impact before approving), **Demand Trajectory Forecast Chart** inside the rack inspector, plus a lightweight **2D List Fallback**.

3. **Inventory — Products, Orders, Cargo & Suppliers**
   - Product CRUD with full `unit_cost`, `selling_price`, and `min_order_qty` hydration, **FK-safe Product Archival** (`is_archived`) preserving order/finance history, atomic stock reservations (`BEGIN IMMEDIATE`), and **budget-enforced inbound orders**.
   - Incoming/outgoing orders, cargo quantities & weights (kg), staged **AI Purchase Order Drafts**, and CSV import/export.

4. **Finance — SupplyFinance Operational Finance & MILP Budget Optimizer**
   - `Decimal` / `Numeric(14, 2)` precision across purchasing budgets (`₹`), committed POs, settled expenditure, realized sales revenue, gross profit, inventory valuation, and clamped exhaustion forecasts (`<= 3,650` days).
   - **Settled vs Committed vs Revenue Cashflow Chart**, **Prioritized Budget Allocation Chart**, **What-If MILP Budget Simulator (`scipy.optimize.milp`)**, and **Controlled 60-Day 3-Strategy Purchasing Backtest** (`Fixed Threshold` vs `Forecast Only` vs `ML-Informed MILP`).

5. **Automations — SupplyOS Autopilot & SupplyFlow Visual Editor**
   - **Autopilot Control Tab:** 1-click ON/OFF toggle, plain-language business objectives (*Prevent Stockouts First*, *Balance Stock & Cash*, *Protect Cash & Cut Overstock*), cycle budget cap, provenance/confidence indicators, and explainable decision feed.
   - **SupplyFlow Engine:** Persistent 5-field cron scheduler with minute-slot deduplication, crash/restart recovery (`recover_interrupted_executions`), event triggers (`stock_changed`, `new_order`, `budget_updated`), downstream node resumption upon manager approval, and **Pause / Resume / Cancel** execution controls.
   - **Visual Flow Editor (`@xyflow/react`):** Fullscreen canvas mode, collapsible palette & contextual inspector (structured graphical forms with zero raw JSON editing), icon-based nodes with execution status badges, condition-colored animated edges, and Zoom-to-Fit / Focus controls.

6. **Intelligence — SupplyBrain Alerts, Sandbox Simulator & Model Evaluation**
   - Live alerts distinguishing **Operational Anomaly Scans** from **Synthetic Calibration Metrics** and exposing **Dataset Provenance** (`demo` / `observed` vs `simulated_backfill` snapshots).
   - Isolated SQLite-backup sandbox (`/demo/e2e-scenario`) so demonstrations and What-If stress tests never corrupt operational warehouse tables.

7. **SupplyOS AI Copilot Drawer (Context-Aware + Offline-Safe)**
   - Passes active page context and conversation history to grounded backend tools, returning clickable summary recommendation cards (`navigate_tab`) and confirmation-gated actions (`save_workflow_draft`, `run_replenishment_workflow`). Works completely offline via deterministic ML/MILP tools when no external LLM key is configured.

---

## Security & Reliability Guardrails (SupplyOS 3.0)

- **Remote Tunnel Protection:** Loopback access (`127.0.0.1` / `localhost`) stays friction-free for local development while proxied or remote requests (`cf-connecting-ip`, `x-forwarded-host`, non-loopback hosts, or `SUPPLYOS_AUTH_REQUIRED=true`) require passcode authentication backed by HMAC-SHA256 cookies (`/api/auth/status|login|logout`).
- **Encrypted Copilot Credentials:** External LLM API keys are encrypted on disk (`enc:v1:`) inside `backend/data/copilot_config.json` rather than stored in plaintext.

---

## Quick Start (Windows)

### One-Click Startup
Double-click `start.bat` or run in PowerShell:
```powershell
.\start.ps1
```

### Manual Setup (Production / Integrated Mode)

#### 1. Backend (Python 3.12 + FastAPI)
```powershell
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python.exe init_demo.py --reset --train-ml --model prophet
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

#### 2. Frontend (React 19 + TypeScript + Three.js + React Flow)
```powershell
cd frontend
pnpm install
pnpm run build
# Served automatically at http://127.0.0.1:8000/ alongside /api/* and /docs
```

---

## Verification & Measured Checks (SupplyOS 3.0)

```powershell
# Backend automated test suite (25 tests across Phases 1–4, ML, Finance, Orders, Workflows, Autopilot)
cd backend; .venv\Scripts\pytest.exe -v
# Latest result: 25 passed in 50.58s

# Frontend strict typecheck & production build
cd frontend; pnpm run build
# Latest result: tsc --noEmit && vite build -> 2,185 modules transformed, built in 7.39s
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/ML_EVALUATION.md](docs/ML_EVALUATION.md), [docs/DATASET.md](docs/DATASET.md), [docs/USER_GUIDE.md](docs/USER_GUIDE.md), and [docs/UI_REFERENCE.md](docs/UI_REFERENCE.md) for complete documentation.
