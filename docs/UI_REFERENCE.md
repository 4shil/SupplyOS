# SupplyOS 3.0 — UI Reference (Every Page & Component)

This document describes the visual structure, layout grids, design tokens, controls, overlays, and responsive behavior of every page and UI component in **SupplyOS 3.0**.

---

## 1. Visual Design System ([index.css](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/index.css))

### Color & Surface Palette (`:root`)
| Token | Hex | Role |
|---|---|---|
| `--bg` | `#0c1317` | Root application background |
| `--surface` | `#121b21` | Primary cards (`.panel`, `.kpi-box`, `.modal-card`) |
| `--surface-2` | `#17232b` | Nested cards (`.rack-item-card`), inputs, secondary buttons |
| `--border` / `--border-strong` | `#26353f` / `#354854` | Crisp 1px panel/control dividers |
| `--text` / `--muted` | `#e2e8ec` / `#8fa2ad` | Primary copy & secondary metadata |
| `--amber` | `#ffb43c` | Primary CTA accent, active nav highlight, AI forecast curve |
| `--green` | `#22c55e` | Healthy inventory, completed states, positive revenue |
| `--yellow` | `#f59e0b` | Warning / approaching shortage / awaiting approval |
| `--red` | `#ef4444` | Critical stockout risk / urgent alerts / danger actions |
| `--blue` | `#3b82f6` | Overstock / inbound order / baseline comparison |
| `--grey` | `#64748b` | Empty rack / inactive / cancelled state |

### Shared UI Primitives
- **Typography:** `Inter`, system sans-serif stack; `font-variant-numeric: tabular-nums` on KPIs, tables, and key-value cells for aligned numbers.
- **Grids & Panels:** `.kpi-row` (5 columns), `.kpi-row-4` (4 columns), `.grid-2` (2 equal columns), `.grid-3-2` (`1.45fr 1fr` split), `.kv-grid` (2-column metric cells), `.panel` (`15px 16px` padding, `5px` radius).
- **Buttons:** `.btn` (subtle bordered button), `.btn-primary` (amber `#ffb43c` fill with `#11191e` dark text), `.btn-danger` (red-tinted outline), `.btn-sm` (`4px 9px` compact button).
- **Status Pills:** `.badge` with semantic variants `.badge-green`, `.badge-yellow`, `.badge-red`, `.badge-blue`, `.badge-grey`.
- **Responsive Breakpoints:**
  - `<= 1100px`: `.kpi-row` drops from 5 to 3 columns; `.grid-2`, `.grid-3-2`, and `.supplyflow-editor-grid` stack to 1 column (`minmax` center canvas keeps `min-height: 420px`).
  - `<= 900px`: `.sidebar` narrows from `228px` to `196px`; `.inspector-docked` narrows from `360px` to `300px`.
  - `<= 760px`: `.app-shell` switches to vertical stack; `.sidebar` becomes a horizontal scrollable top strip (`.nav-list` row, `.sidebar-footer` hidden); KPI rows wrap to 2 columns.

---

## 2. Application Shell & Persistent Chrome ([App.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/App.tsx), [Sidebar.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/components/Sidebar.tsx))

### Shell Geometry (`.app-shell`)
Full-viewport flex container (`100dvh`, `overflow: hidden`):
1. **Left Sidebar (`.sidebar`, `228px` fixed width on `#0f171c`):**
   - **Brand Block:** Amber `S` emblem (`.brand-mark`) + `SupplyOS` / `WAREHOUSE OS 2.0`.
   - **Navigation Stack (`.nav-list`):** 6 icon+label buttons (`Overview`, `Warehouse`, `Inventory`, `Finance`, `Automations`, `Intelligence`). Active item gets `#ffb43c14` tint + `#ffb43c` text.
   - **Sidebar Footer:** Conditional `DEMO ENVIRONMENT` amber pill (`.demo-pill`), full-width primary **`AI Copilot`** button, and **`Setup Guide / Demo`** button.
2. **Main Workspace (`.workspace`):**
   - **Top Bar (`.topbar`, `58px` height on `#10181d`):** Displays current page title (`15px`) + subtitle (`11px`) on the left, and persistent **`Ask Copilot`** primary button on the right.
   - **Page Viewport (`.page-scroll`):** Vertically scrollable area (`20px 22px 28px` padding, `18px` vertical gap) except `Warehouse` which fills the viewport cleanly via `.scene-stage`.

---

## 3. Page-by-Page UI Breakdown

### Page 1 — `Overview` ([OverviewPage.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/pages/OverviewPage.tsx))
**Human-First Daily Task Inbox inside `.page-scroll`:**
1. **Header Action Strip (`.panel`):** Daily summary sentence + **`Receive Stock`**, **`Remove Stock`**, **`New Order`**, and **`3D Warehouse`**.
2. **Autopilot Control Strip (`.panel`):** `.switch-pill` 1-click toggle, active objective badge, ML vs Rule Fallback badge, provenance subtitle, **`Configure Goal`**, and **`Scan Now`**.
3. **4-Column Operational Health Strip (`.kpi-row-4`):** Available Cash Budget, Immediate Attention, Prepared Replenishments, Warehouse Utilization %.
4. **Main 2-Column Inbox Grid (`.task-inbox-grid`):**
   - **Left Column:** **Prepared Decisions Awaiting Your Approval** (consequence preview, confidence badge, **`Approve`/`Reject`**, staged PO preview bar) + **What Needs Attention Now** (budget shortfalls, anomalies, urgent shortage `.task-card-*` alerts with **`Why?`** toggle & quick action).
   - **Right Column:** **Upcoming Deliveries** (`Receive`/`Deliver` confirmation modal) + **Recent Automated & Team Activity** live feed (`autopilot`, `supplyflow`, `supplybrain`, `user`).

---

### Page 2 — `Warehouse` ([WarehousePage.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/pages/WarehousePage.tsx), [WarehouseScene.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/scene/WarehouseScene.tsx))
**Full-Height Viewport (`.scene-stage`, zero page scroll in 3D mode):**
1. **Floating Top-Left HUD (`.hud-top-left` in 3D; static top strip in 2D):**
   - **Row 1 (`.hud-bar`):** **`Locate SKU or product...`** search box (`.search-results-dropdown` across all sites; clicking pans camera onto target rack), Warehouse dropdown, Visualization Mode dropdown, **`3D View` / `2D List`** toggle, and **`Sync`**.
   - **Row 2 (`.hud-bar`):** Interactive filter pills (`.legend-chip`) with colored circular dots matching the currently selected visualization mode.
2. **Primary Canvas (`renderMode === '3d'`):**
   - Orthographic Three.js `<Canvas frameloop="demand" dpr={[1, 1.5]} shadows={PCFSoftShadowMap} />` on dark `#11191e` background.
   - Instanced low-poly warehouse structures (`InstancedWarehouseParts`), directional `CampusLight` tracking camera target with static shadow-map caching, multi-site spacing (`idx * 180`), floor `<Grid>`, and smooth `StrategyCamera`.
   - **Bottom-Left Hint Pill (`.hud-bottom-left`):** Non-blocking control hint (`pointer-events: none`).
3. **Fallback 2D View (`renderMode === '2d'`):**
   - Full-height side-by-side layout: scrollable rack table on the left (`Shelf`, `Products`, `Total Units`, `Mode Status`, `Top Notice`, `Inspect`) + docked inspector on the right.
4. **Right Slide-Over / Docked Inspector (`.inspector-drawer` in 3D / `.inspector-docked` in 2D, `360px` width, amber top accent):**
   - **Rack Mode:** Header (`Aisle X · Shelf Y` + status badge), stacked `.rack-item-card` items showing available qty, INR value, `% risk` badge, **Autopilot Draft Preview** (`+qty` stock projection), plain headline/explanation banner, `.kv-grid`, action bar (**`Order N`**, **`+ Add`**, **`- Remove`**), and collapsible **`Show supplier & historical stats`** containing supplier metrics + compact `ForecastLineChart` (`height={145}`).
   - **Dock / Truck / Site Modes:** Displays bay status (`Loading Active` / `Available`), shipment weight & destination, or site utilization KPIs. Closing via `X` or `Esc`.

---

### Page 3 — `Inventory` ([InventoryPage.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/pages/InventoryPage.tsx))
**Sub-Tabbed Control Surface inside `.page-scroll`:**
1. **Top Navigation & CSV Bar (`.panel`):**
   - Left sub-tabs: **`Products (N)`**, **`Orders & Cargo (N)`**, **`AI PO Drafts (N)`**, **`Suppliers & History`**.
   - Right tools: **`Export CSV`**, **`Import CSV`** (hidden file input styled as `.btn-sm`), and primary **`+ New Product`** (or **`+ New Order`** on the Orders tab).
2. **`Products` Sub-tab:**
   - **Filter Strip:** Full-flex search input + warehouse dropdown + status dropdown (`Running Out`, `Low Soon`, `Healthy`, `Overstocked`).
   - **Product Table (`.table-wrap`):** Rows showing Product/SKU/category, Warehouse & Aisle/Shelf, Available qty, Supplier & lead time, color badge, and 4 inline actions (**`+ Add`**, **`- Remove`**, **`Edit`**, **`Delete`**).
3. **`Orders & Cargo` Sub-tab:**
   - Order table showing `inbound`/`outbound` badge, counterpart/city, cargo qty + kg weight + item summary, warehouse, expected date, delivery badge (`Waiting`, `Confirmed`, `On the Way`, `Delivered`), and **`Mark Received` / `Mark Delivered`** confirmation modal trigger.
4. **`AI PO Drafts` Sub-tab:**
   - Panel header with **`Go to Approvals`** button + 7-column table (`Draft #`, `Product`, `Warehouse`, `Qty`, `Total Cost`, `Status`, `Reason`).
5. **`Suppliers & History` Sub-tab (`.grid-2`):**
   - Left card: **Suppliers** table (`Supplier`, `Country`, `Lead Time`, `Reliability %`).
   - Right card: **Recent Stock Movements** table (green `+` / red `-` delta values + reference).
6. **Product Add/Edit & Confirmation Modals (`.modal-backdrop` -> `.modal-card`):**
   - `.form-grid` (2-column form inputs) with collapsible **`Optional shelf & threshold settings`** (MOQ, low-stock threshold).

---

### Page 4 — `Finance` ([FinancePage.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/pages/FinancePage.tsx))
**Operational Finance & Interactive MILP Simulator inside `.page-scroll`:**
1. **Top Sub-Tab & Budget Bar (`.panel`):**
   - Sub-tabs: **`Financial Overview`**, **`Budget Optimizer & What-If`**, **`Ledger (N)`**, **`Product Margins`**.
   - Right CTAs: **`Edit Monthly Budget`** modal trigger and **`+ Record Expense / Sale`** primary modal trigger.
2. **`Financial Overview` Sub-tab:**
   - **5-KPI Strip (`.kpi-row`)** + **2-Column Analytics (`.grid-2`)** + interactive full-width **`FinanceCashflowChart`** (`Settled Expenditure`, `Committed Orders`, `Sales Revenue` over time with hover tooltip).
3. **`Budget Optimizer & What-If` Sub-tab:**
   - Interactive slider/numeric cap + **`BudgetAllocationChart`** + **Controlled 3-Strategy Backtest Table** + side-by-side *Prioritized Purchases* / *Deferred Purchases* tables.
4. **`Ledger` Sub-tab:** Toolbar with CSV Export/Import + 6-column transaction table (`Date`, `Type`, `Status`, green `+` / white `-` amount, `Reference`, `Description`).
5. **`Product Margins` Sub-tab:** 7-column valuation table (`SKU / Product`, `Cost Price`, `Selling Price`, green `Unit Margin`, `Stock Units`, `Cost Value`, `Retail Value`).

---

## 5. Page 5 — `Automations` ([AutomationsPage.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/pages/AutomationsPage.tsx))

**Autopilot & SupplyFlow `@xyflow/react` Visual Automation Center inside `.page-scroll`:**
1. **Top Sub-Tab Bar (`.panel`):** **`Autopilot Control`**, **`Workflows (N)`**, **`Approvals (N)`**, **`Visual Flow Editor`**, plus **`+ New Workflow`**.
2. **`Autopilot Control` Sub-tab:** `.switch-pill` ON/OFF toggle, 3 plain-language goal cards, Cycle Budget & Interval inputs, provenance/confidence/fallback strip, and `.task-card` decision feed with **`Approve` / `Reject` / `Dismiss`**.
3. **`Workflows` & `Approvals` Sub-tabs:** Toggle switches, execution history with **`Pause` / `Resume` / `Cancel` / `Inspect`**, and human approval cards.
4. **`Visual Flow Editor` Sub-tab:**
   - **Toolbar:** Palette/Inspector collapse buttons, Zoom **`Fit` & `Focus`**, **`Arrange`**, **`Save`**, **`Duplicate`**, **`Execute`**, and **Fullscreen Canvas** (`.supplyflow-editor-fullscreen`).
   - **3-Pane Editor Grid (`.supplyflow-editor-grid`):** Collapsible left Node Palette, center `@xyflow/react` canvas with icon-based `SupplyFlowNode` cards (`244px`) & condition-colored edges, and right **Contextual Inspector** (structured form inputs for nodes and edge branch conditions; no raw JSON editor).
   - **Interactive Execution Timeline:** Displays beneath the canvas with live **`Pause` / `Resume` / `Cancel`** actions.

---

## 6. Page 6 — `Intelligence` ([IntelligencePage.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/pages/IntelligencePage.tsx), [Charts.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/components/Charts.tsx))

**SupplyBrain Monitoring, Simulation & Academic Center inside `.page-scroll`:**
1. **Top Action Strip (`.panel`):**
   - Left sub-tabs: **`SupplyBrain Alerts (N)`**, **`Scenario Simulator & E2E Demo`**, **`Model Training & Evaluation`**, **`Advanced Settings & Diagnostics`**.
   - Right model triggers: **`Scan Anomalies`** and **`Train Risk Classifier`**.
2. **`SupplyBrain Alerts` Sub-tab (`.grid-2`):**
   - **Left:** Open Isolation Forest `.rack-item-card` alerts with severity badge (`red`/`yellow`), explanation, and **`Mark Reviewed`** / **`Dismiss`** buttons.
   - **Right:** LightGBM 4-KPI mini-strip (`Precision`, `Recall`, `F1 Score` green, `PR-AUC` amber) + top 6 weighted feature importance rows.
3. **`Scenario Simulator & E2E Demo` Sub-tab (`.grid-2`):**
   - **Left — Isolated Scenario Simulator:** Disruption dropdown + magnitude `%` input + **`Run Isolated Simulation`** button -> renders preview card showing impact banners, 3D rack color transitions, SupplyFlow response, and MILP summary (zero DB mutation).
   - **Right — Mandatory 11-Step E2E Demo:** Overview checklist + **`Run 11-Step E2E Scenario (Steps 1–8)`** button -> renders green completion summary card with **`Approve on Overview (Steps 9–11)`** and **`Inspect 3D Warehouse`** navigation buttons.
4. **`Model Training & Evaluation` Sub-tab:**
   - **5-KPI Benchmark Row (`.kpi-row`):** Prophet wins, Avg MAE/RMSE/WAPE vs Baseline, LightGBM F1/PR-AUC, Isolation Forest P/R/F1, and MILP vs Fixed-Threshold coverage %.
   - **Training Controls Card:** SKU selector, **`Retrain SKU`**, compute engine selector (`Prophet CPU` vs `PyTorch CUDA GPU`), and **`Train All SKUs`** (polls job progress banner every `1.2s`).
   - **SVG Forecast Chart (`ForecastLineChart`):** Responsive `760×250` SVG plotting green `actual` line, amber `yhat` forecast line, translucent `#ffb43c22` 80% prediction band, dashed blue Moving-Average `baseline`, and interactive hover crosshair/tooltip.
5. **`Advanced Settings & Diagnostics` Sub-tab (`.grid-2`):**
   - **Left:** External LLM API Endpoint, Model name, and masked API Key form.
   - **Right:** **`Import Historical Demand CSV`** uploader + 4-cell `.kv-grid` showing active Hardware (`GPU` / `CPU`), SQLite DB size (`KB`), demand row count, and workflow/transaction totals.

---

## 7. Overlay Drawers & Modals

- **AI Copilot Drawer ([CopilotDrawer.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/components/CopilotDrawer.tsx)):** Right-docked (`460px` wide, `100dvh`, amber left border) over `.modal-backdrop`. Sends active page context and conversation history, rendering clickable summary cards (`navigate_tab`), navigation shortcuts, and confirmation-gated action buttons.
- **Quick Stock & Quick Order Modals ([QuickActionModals.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/components/QuickActionModals.tsx)):** Two-step stock adjustment modal (select SKU + quantity + optional note -> amber preview diff confirmation) and full inbound/outbound order modal.
- **Onboarding Modal ([OnboardingModal.tsx](file:///c:/Users/ashil/AI-Projects/SupplyOS/frontend/src/components/OnboardingModal.tsx)):** Guided 3-step modal switching cleanly between Demo Environment loading, Warehouse creation, and CSV/First-Product onboarding.
