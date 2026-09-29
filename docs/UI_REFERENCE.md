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

