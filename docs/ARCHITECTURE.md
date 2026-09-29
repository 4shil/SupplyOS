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

