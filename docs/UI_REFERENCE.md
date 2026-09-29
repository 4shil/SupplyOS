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

