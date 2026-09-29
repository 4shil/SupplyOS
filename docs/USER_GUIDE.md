# SupplyOS 3.0 — Complete Page-by-Page & Function Guide

This guide explains **every page, every panel, and every interactive button/function** in **SupplyOS 3.0** based directly on the implemented system.

---

## Global Chrome (Always Available)

### Left Sidebar ([Sidebar.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/components/Sidebar.tsx))
- **Brand Header (`SupplyOS / Warehouse OS 2.0`):** Application identity badge.
- **6 Primary Navigation Tabs:**
  1. `Overview` — Daily operational briefing
  2. `Warehouse` — 6-mode 3D digital twin & 2D shelf list
  3. `Inventory` — Products, orders, cargo, AI PO drafts, suppliers & movement ledger
  4. `Finance` — SupplyFinance budgets, cashflow, MILP What-If optimizer & margins
  5. `Automations` — SupplyFlow templates, approval queue & React Flow graph editor
  6. `Intelligence` — SupplyBrain alerts, isolated simulator, 11-step E2E demo & ML center
- **Footer Actions:**
  - `Demo Environment` badge (shown when demonstration dataset is active)
  - `AI Copilot` button — Opens the right-hand AI Copilot drawer
  - `Setup Guide / Demo` button — Opens the 3-step onboarding / demo reset modal

### Top Header Bar ([App.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/App.tsx))
- Displays the active tab title and plain-language subtitle.
- **`Ask Copilot` button** — Opens the `SupplyOS AI Copilot` drawer from any page.

### Global Quick Modals ([QuickActionModals.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/components/QuickActionModals.tsx) & [OnboardingModal.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/components/OnboardingModal.tsx))
- **Quick Stock Modal (`+ Add Stock` / `- Remove Stock`):** Lets any worker select a product and warehouse, enter a unit quantity, and commit an atomic stock addition or removal into SQLite (`StockMovement` + `InventoryRecord`).
- **Quick Order Modal (`Create Order`):** Creates an inbound purchase order (replenishing inventory & committing budget) or outbound customer delivery (reserving stock & recording weight/destination).
- **Onboarding & Demo Modal (`Setup Guide / Demo`):** Choose between **One-Click Demo Mode** (`50` products, `3` warehouses, `12` months demand) or **Fresh Warehouse Setup** (custom warehouse + first product or CSV import).

---

## Page 1: Overview ([OverviewPage.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/pages/OverviewPage.tsx))

Designed as a human-first **Daily Operational Task Inbox** prioritizing approvals, urgent actions, and deliveries:

1. **Daily Header & Quick Actions**
   - Summarizes how many critical items need attention and how many prepared plans await approval.
   - Quick buttons: **`+ Receive Stock`**, **`- Remove Stock`**, **`New Order`**, and **`3D Warehouse`**.

2. **Autopilot Operational Strip**
   - **1-click Autopilot Switch:** Toggle SupplyOS Autopilot ON/OFF without leaving the homepage.
   - Displays the selected business goal (*Prevent Stockouts First*, *Balance Stock & Cash*, *Protect Cash & Cut Overstock*), model provenance, confidence %, fallback mode indicator, **`Configure Goal`** button, and **`Scan Now`** manual trigger.

3. **High-Signal Summary Bar (4 Cards)**
   - **Available Cash Budget** (plus committed POs), **Immediate Attention** (critical stockouts), **Prepared Replenishments** (staged PO drafts waiting approval), and **Warehouse Utilization (%)**.

4. **Left Task Inbox Column**
   - **Prepared Decisions Awaiting Your Approval:** Displays Autopilot/SupplyFlow proposals with confidence %, expected consequences (`If approved: ...`), estimated financial commitment, and **`Approve`** / **`Reject`** controls, plus a summary strip of staged PO drafts with **`Preview in 3D Twin`**.
   - **What Needs Attention Now:** Combines predicted budget shortfalls, open anomaly alerts (`Mark Reviewed`), and plain-language shortage recommendations with progressive **`Why?`** disclosure and **`Order N` / `Inspect`** buttons.

5. **Right Operations Feed Column**
   - **Upcoming Deliveries:** Open inbound/outbound shipments with **`Receive` / `Deliver`** confirmation modal that updates physical inventory and financial settlement records atomically.
   - **Recent Automated & Team Activity:** Live chronological feed color-coded by actor (`autopilot`, `supplyflow`, `supplybrain`, `user`).

---

## Page 2: Warehouse ([WarehousePage.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/pages/WarehousePage.tsx))

An interactive **Three.js / React Three Fiber 3D Digital Twin** synchronized directly with SQLite and ML models:

1. **Top HUD Controls, Search & Legends**
   - **SKU / Product Search (`Locate SKU or product...`):** Searches stocked items across all warehouses; selecting a hit switches to that warehouse, selects the exact rack, and smoothly glides the 3D camera directly to that shelf.
   - **Warehouse Selector:** Switch camera focus seamlessly between warehouses with current space utilization %.
   - **6 AI Visualization Modes:**
     1. *Current Inventory* — Green (Healthy), Yellow (Low Soon), Red (Running Out), Blue (Overstocked), Grey (Empty).
     2. *Predicted Stock Shortages* — Driven by LightGBM probabilities (`>=65%` High Red, `30–64%` Medium Yellow, `<30%` Low Green).
     3. *Overstock Risk* — Highlights shelves with excess slow-moving capital (Blue) vs balanced (Green).
     4. *Demand Intensity* — Visualizes high-velocity SKUs (Red) vs moderate (Yellow) vs slow-moving (Blue).
     5. *Inventory Value* — Colors racks by total INR stock valuation (`>=₹75k` Blue, `₹25k–75k` Green, `<₹25k` Yellow).
     6. *Recommended Stock Movements* — Shows Urgent Restock (Red), Restock Suggested (Yellow), Transfer Candidate (Blue), or No Movement (Green).
   - **`3D View` / `2D List` Toggle:** Switches between the Three.js orthographic canvas (with instanced racks, docks, and trucks) and a lightweight low-power **2D Shelf Table** for older laptops.
   - **`Sync` button + Interactive Legend Chips:** Refresh live scene geometry or filter racks by status color.

2. **Click-to-Inspect Drawer (`inspectorNode`)**
   - **Clicking a Rack (`Aisle X · Shelf Y`):** Shows product quantities, INR inventory value, LightGBM `% risk` badge, **Autopilot Draft Preview** (`+qty` stock impact projection with **`Review Approval`** link when staged PO drafts target that rack), plain-language headline/explanation, Predicted 30d Demand, Est. Shortage Date, Financial Impact (`₹`), Suggested Reorder Qty, quick `Order N` / `+ Add` / `- Remove` buttons, and an expandable **`Show supplier & historical stats`** panel containing both KPIs and a compact **Demand Trajectory & 30-Day Forecast SVG chart**.
   - **Clicking a Loading Bay / Truck / Warehouse Floor:** Inspects bay availability, active shipment weight/units, destination, or site-wide truck and rack counts.

---

## Page 3: Inventory ([InventoryPage.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/pages/InventoryPage.tsx))

Centralized product, logistics, PO draft, and supplier administration across **4 sub-tabs**:

1. **Top Action Bar (Shared)**
   - **`Export CSV`** (`/api/inventory/export.csv`) and **`Import CSV`** (`/api/inventory/import.csv`) for spreadsheet compatibility.
   - **`+ New Product`** (opens Create Product modal with SKU, category, supplier, cost price, selling price, starting stock, and collapsible MOQ/threshold options) or **`+ New Order`** when viewing Orders.

2. **`Products` Sub-tab**
   - Search bar (name/SKU) + Warehouse filter + Stock Level filter (`All`, `Running Out`, `Low Soon`, `Healthy`, `Overstocked`).
   - Clean product table with location/shelf, stock count, supplier lead time, status badge, and row actions: **`+ Add`**, **`- Remove`**, **`Edit`**, and **`Delete`** (with confirmation).

3. **`Orders & Cargo` Sub-tab**
   - Shows inbound and outbound orders, partner/destination city, cargo unit count & weight (kg), line items, expected date, status badge (`Waiting`, `Confirmed`, `On the Way`, `Delivered`), and **`Mark Received` / `Mark Delivered`** confirmation action.

4. **`AI PO Drafts` Sub-tab**
   - Lists `PurchaseOrderDraft` proposals staged by `SupplyBrain` MILP optimization and `SupplyFlow` automations (`Draft #`, SKU, target warehouse, quantity, total cost, approval status, and AI reasoning), with **`Go to Approvals`** shortcut.

5. **`Suppliers & History` Sub-tab**
   - Two side-by-side tables:
     - **Suppliers:** Contact email, country, lead time (days), reliability score (%).
     - **Recent Stock Movements:** Latest 20 inventory deltas (`+`/`-`) with reference tags (`MANUAL_ADD`, `ORDER_DELIVERED`, etc.).

---

## Page 4: Finance ([FinancePage.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/pages/FinancePage.tsx))

**SupplyFinance** connects operational purchasing budgets directly to predictive ML and optimization across **4 sub-tabs**:

1. **Top Controls**
   - **`Edit Monthly Budget`** — Configure the active purchasing budget name and total INR (`₹`) ceiling.
   - **`+ Record Expense / Sale`** — Manually add an `Operating Expense`, `Purchase Expense`, or `Sales Revenue` entry to the financial ledger.

2. **`Financial Overview` Sub-tab**
   - **5 KPI Cards:** Active Budget, Available Funds (% utilized), Committed POs vs Completed Spend, Sales Revenue vs Gross Profit, and Inventory Cost Valuation (+ Retail Value).
   - **Predictive Financial Intelligence (SupplyBrain):** Forecasts 30-day purchase cost vs available funds, alerts on predicted shortfalls, estimates **Budget Exhaustion Date** (safely clamped `<= 3,650d`), calculates **Overstock Capital Tied Up**, and quantifies **Margin at Risk from Stockouts**.
   - **Actual vs Committed vs Predicted Spend Bars + Cashflow Chart:** Visual progress bars plus an interactive SVG **`Settled Spend, Committed POs & Sales Revenue Over Time`** chart distinguishing completed outlays, committed POs, and realized sales revenue.

3. **`Budget Optimizer & What-If` Sub-tab**
   - Interactive slider + number input + **`Reset to Live Budget`** button backed live by `scipy.optimize.milp` (HiGHS solver).
   - **KPIs + Visual Budget Allocation:** Optimized Spend & Remaining Cash, Expected Profit Protected (`₹`), **MILP vs Fixed Threshold Coverage (%)**, Deferred SKUs, and a proportional **Prioritized Budget Allocation Chart**.
   - **Controlled 60-Day 3-Strategy Purchasing Backtest:** Compares *Conventional Fixed-Threshold*, *Forecast-Based (No Budget MILP)*, and *ML-Informed MILP Optimization* over identical budgets (`stockout_events`, `unmet_demand_units`, `inventory_availability_pct`, `total_purchasing_spend`, `simulated_realized_profit`).
   - **Side-by-Side Tables & Staging:** *Prioritized Purchases* vs *Deferred Purchases*, plus **`Prepare Approved Drafts via SupplyFlow`** button.

4. **`Ledger` Sub-tab**
   - Chronological transaction history (`tx_date`, type, committed/completed status, `+`/`-` INR amount, reference, description) plus **`Export CSV`** and **`Import CSV`**.

5. **`Product Margins` Sub-tab**
   - Per-SKU unit purchase cost, selling price, unit profit margin (`₹` and `%`), stock units on hand, cost valuation, and retail valuation.

---

## Page 5: Automations ([AutomationsPage.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/pages/AutomationsPage.tsx))

**SupplyOS Autopilot & SupplyFlow Visual Automation Center** across **4 sub-tabs**:

1. **`Autopilot Control` Sub-tab**
   - **1-Click Policy Switch + Plain-Language Objectives:** Enable/disable continuous monitoring, pick between *Prevent Stockouts First*, *Balance Stock & Cash*, or *Protect Cash & Cut Overstock*, set `Max Budget per Cycle (₹)` and `Check Interval (minutes)`, **`Save Policy`**, or **`Run Autopilot Now`**.
   - Shows live **Model Provenance**, **Confidence %**, and **ML + MILP Active vs Formula Fallback** indicator, plus the **Autopilot Decision Feed** with inline **`Approve` / `Reject` / `Dismiss`** controls.

2. **`Workflows` Sub-tab**
   - Shows all persistent workflows with active switches (`api.toggleWorkflow`), cron schedule badges, last run status summaries, **`Run Now`**, and **`Open in Visual Editor`**.
   - **Recent Execution History:** Live audit table with **`Pause`**, **`Resume`**, **`Cancel`**, and **`Inspect`** controls.

3. **`Approvals` Sub-tab**
   - Central queue of paused approval checkpoints showing financial commitment estimates (`₹`) and **`Approve & Execute` / `Reject`** controls (approving automatically resumes downstream workflow nodes).

4. **`Visual Flow Editor` Sub-tab (`@xyflow/react`)**
   - **Toolbar:** Collapsible Palette & Inspector buttons, Workflow switcher, name editor, Zoom **`Fit`** & **`Focus`**, **`Arrange`**, **`Save`**, **`Duplicate`**, **`Execute`**, and **Fullscreen Canvas (`Maximize2`)**.
   - **Icon-Based Graph Nodes & Conditional Edges:** Color-coded status badges (`completed`, `waiting_approval`, `paused`, `cancelled`, `failed`) with condition-colored animated edges (`Yes` green / `No` red / default amber).
   - **Contextual Graphical Inspector (No Raw JSON):** Visual dropdowns and numeric controls for schedule presets, risk probability thresholds, `if/else` metric comparisons, product color filters, budget overrides, and edge branch conditions.
   - **Execution Timeline:** Step-by-step table beneath the canvas with **`Pause` / `Resume` / `Cancel`** buttons and click-to-highlight node inspection.

---

## Page 6: Intelligence ([IntelligencePage.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/pages/IntelligencePage.tsx))

**SupplyBrain** diagnostics, isolated what-if simulations, model evaluation, and configuration across **4 sub-tabs**:

1. **Top Action Buttons (Shared)**
   - **`Scan Anomalies`** — Runs `IsolationForest` across movements, demand spikes, and supplier pricing.
   - **`Train Risk Classifier`** — Trains `LGBMClassifier` on chronological historical windows and updates feature importances.

2. **`SupplyBrain Alerts` Sub-tab**
   - **Left Panel (Isolation Forest):** Lists open `AnomalyAlert`s with severity badge (`high`/`medium`) and **`Mark Reviewed`** / **`Dismiss`** buttons.
   - **Right Panel (LightGBM):** Displays `Precision`, `Recall`, `F1 Score`, `PR-AUC`, and ranked feature contributions (e.g., stock turnover, demand velocity, lead time).

3. **`Scenario Simulator & E2E Demo` Sub-tab**
   - **Isolated Scenario Simulator:** Choose a disruption (`Sudden Demand Increase`, `Supplier Price Increase`, `Delayed Inbound Shipment`, `Purchasing Budget Reduction`, `Unexpected Inventory Discrepancy`) and impact magnitude `%`. Previews alerts, 3D rack color transitions, SupplyFlow reactions, and MILP re-optimization **without modifying real database records**.
   - **Mandatory 11-Step End-to-End Intelligence Demo:** Executes Steps 1–8 live (`ELEC-101` demand surge -> Prophet forecast -> LightGBM risk -> Red/Yellow 3D racks -> SupplyFlow *Intelligent Replenishment* -> tight ₹25k budget crunch -> SciPy MILP plan -> staged PO drafts awaiting approval), then links directly to **Overview** or **3D Warehouse** to complete Manager Approval (Steps 9–11).

4. **`Model Training & Evaluation` Sub-tab**
   - **5 Evaluation KPI Cards:** Prophet vs Moving-Avg wins, Avg Forecast MAE/RMSE/WAPE vs Baseline WAPE, LightGBM F1/PR-AUC, **Isolation Forest (Synthetic Calibration)** P/R/F1 separated from live alerts, and MILP vs Fixed-Threshold shortage coverage (%).
   - **Dataset Provenance Banner & 60-Day Strategy Comparison Table:** Explicitly reports `demand_sources` / `snapshot_sources` and compares the 3 purchasing strategies under identical historical budgets.
   - **Interactive Retraining Controls:** Choose SKU + Engine (`Prophet Time-Series (CPU)` or `PyTorch Neural Net (CUDA GPU)` when hardware supports it) and click **`Retrain SKU`** or **`Train All SKUs`**.
   - **Chronological Forecast Chart:** Plots historical Actuals, Model `yhat`, 80% uncertainty band, and Moving-Average Baseline, or shows clear `insufficient_data` warnings when `< 30` days exist.

5. **`Advanced Settings & Diagnostics` Sub-tab**
   - **External LLM Configuration (Optional):** Configure API endpoint, model name, and API key (stored backend-side; never required for core operations or Copilot local tools).
   - **Datasets & Diagnostics:** Import custom historical demand CSVs (`date, sku, quantity_demanded`), inspect active compute hardware (`GPU` vs `CPU`), SQLite file size, total demand rows, workflows, and financial transaction counts.

---

## Global AI Copilot ([CopilotDrawer.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/components/CopilotDrawer.tsx))
- Context-aware slide-over chat panel passing active page context (`pageContext`) and recent message history (`history`) to controlled backend tools.
- Renders clickable **summary recommendation cards** (`navigate_tab`), **navigation jump buttons**, and confirmation buttons (e.g., **`Stage PO Drafts...`** or **`Save Workflow Draft`**) before modifying any persistent records. Operates 100% offline via deterministic backend fallback when no external LLM key is configured.
