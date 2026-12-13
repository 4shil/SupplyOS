# Attribution & License Compliance

**SupplyOS** is an independent, coherent warehouse & logistics intelligence platform inspired by two reference projects. To respect all licensing terms and avoid license conflicts, SupplyOS implements its frontend, backend, and ML modules independently from scratch while crediting the conceptual and architectural foundations below:

1. **3D-Warehouse-Dashboard (WareTrack)** — `https://github.com/kengcc/3D-Warehouse-Dashboard`
   - **Role in SupplyOS:** Visual foundation and 3D architectural inspiration (orthographic 45° strategy camera, instanced low-poly warehouse geometry, dark industrial command-centre palette with amber highlights, on-demand rendering).
   - **License Note:** Upstream repository contains no explicit open-source license file; accordingly, no source files were copied verbatim. SupplyOS independently implements its Three.js / React Three Fiber 3D scene and adds live backend-connected rack health indicators and drill-down intelligence.

2. **LogiTrack** — `https://github.com/tanisheesh/LogiTrack`
   - **Role in SupplyOS:** Functional reference for Python-based demand forecasting (`Prophet`), evaluation metrics, SQLite warehouse/sales data modeling, and logistics allocation concepts.
   - **License Note:** Upstream repository is licensed under GNU GPL v3.0. To keep SupplyOS MIT-licensed and avoid copyleft redistribution conflicts, no GPL-3.0 code was copied; all FastAPI routes, SQLAlchemy models, Prophet forecasting pipelines, risk scoring, and restocking engines were independently implemented.
