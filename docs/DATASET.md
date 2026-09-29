# SupplyOS — Demonstration Dataset & CSV Formats

## 1. Synthetic Demonstration Dataset

All demonstration records are clearly tagged (`is_demo = True` / `source = "demo"`) and generated deterministically (`numpy.random.default_rng(42)`) in `backend/app/seed.py`:

- **3 Warehouses:**
  - `WH-SGP` — Singapore Hub (12,000 capacity units)
  - `WH-MUM` — Mumbai West Distribution Centre (14,000 capacity units)
  - `WH-SHA` — Shah Alam Regional Hub (11,000 capacity units)
- **6 Suppliers:** Lead times ranging from 4 to 12 days and reliability scores from 91.8% to 98.1%.
- **50 Products:** Distributed across 5 categories (`electronics`, `industrial`, `appliances`, `consumer`, `cold_chain`) and placed across Aisles `A`–`D`, Racks `1`–`4`, Levels `1`–`3`.
- **Health Scenarios:** Intentionally includes critical stockout SKUs (**Red**), approaching shortage SKUs (**Yellow**), healthy SKUs (**Green**), excess/overstocked SKUs (**Blue**), and empty/inactive rack slots (**Grey**).
- **12 Months of Daily Demand:** 365 days per SKU (18,250 rows total) synthesized with Poisson noise, weekday/weekend weekly seasonality, yearly sinusoidal seasonality, and mixed increasing/stable/decreasing trends.
- **Orders & Movements:** 12 inbound/outbound orders with cargo weights and 24 historical stock movements.

## 2. Custom CSV Import Schemas

### Inventory CSV (`POST /api/inventory/import.csv`)
Required columns: `sku`, `name`, `category`, `quantity_on_hand`
Optional columns: `unit`, `unit_weight_kg`, `unit_cost`, `warehouse_code`, `aisle`, `rack`, `level`, `bin`, `min_stock_threshold`, `safety_stock`, `supplier_name`

```csv
sku,name,category,warehouse_code,aisle,rack,level,bin,quantity_on_hand,min_stock_threshold,safety_stock
ELEC-901,Smart Dock Scanner,electronics,WH-SGP,D,4,1,2,120,35,20
```

### Historical Demand CSV (`POST /api/ml/demand/import.csv`)
Required columns: `sku`, `date` (`YYYY-MM-DD`), `quantity`
Optional columns: `warehouse_code`

```csv
sku,date,quantity,warehouse_code
ELEC-101,2026-01-01,14,WH-SGP
ELEC-101,2026-01-02,18,WH-SGP
```
