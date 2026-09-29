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

