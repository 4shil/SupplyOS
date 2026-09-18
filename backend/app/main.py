import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import Base, SessionLocal, engine, ensure_schema_migrations
from app.routers import auth, autopilot, copilot, dashboard, finance, inventory, ml, orders, system, warehouses, workflows
from app.seed import seed_demo_database
from app.services.scheduler_service import recover_interrupted_executions, scheduler_background_loop
from app.services.security import get_or_create_admin_passcode, is_remote_request, verify_auth_token
from app.services.workflow_engine import ensure_prebuilt_workflows


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations()
    get_or_create_admin_passcode()
    print("[SupplyOS Security] Remote access passcode active (stored in backend/data/.admin_passcode)")
    db = SessionLocal()
    try:
        seed_demo_database(db, force_reset=False)
        ensure_prebuilt_workflows(db)
        recovered = recover_interrupted_executions(db)
        if recovered:
            print(f"[SupplyFlow] Safely marked {recovered} interrupted execution(s) from prior run.")
    finally:
        db.close()

    stop_event = asyncio.Event()
    sched_task = asyncio.create_task(scheduler_background_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        sched_task.cancel()
        try:
            await sched_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "SupplyOS — AI-Powered Warehouse & Logistics Intelligence System. "
        "Combines SQLite operational inventory, Prophet demand forecasting, stockout risk scoring, "
        "intelligent restocking, and an optional external LLM Copilot."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def remote_auth_middleware(request: Request, call_next):
    path = request.url.path
    if (
        path.startswith("/api/")
        and path != "/api/health"
        and not path.startswith("/api/auth/")
        and is_remote_request(request)
    ):
        token = request.cookies.get("supplyos_session", "")
        if not token:
            auth_hdr = request.headers.get("authorization", "")
            if auth_hdr.lower().startswith("bearer "):
                token = auth_hdr[7:].strip()
        if not token or not verify_auth_token(token):
            return JSONResponse(status_code=401, content={"detail": "Authentication required for remote access"})
    return await call_next(request)


app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(warehouses.router)
app.include_router(inventory.router)
app.include_router(orders.router)
app.include_router(ml.router)
app.include_router(copilot.router)
app.include_router(system.router)
app.include_router(finance.router)
app.include_router(workflows.router)
app.include_router(autopilot.router)


@app.get("/api/health", tags=["System"])
def health_check():
    return {"status": "ok", "service": "SupplyOS", "version": settings.app_version}


FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    if full_path.startswith("api/") or full_path == "api":
        raise HTTPException(status_code=404, detail="API route not found")
    index_file = FRONTEND_DIST / "index.html"
    if index_file.exists():
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(FRONTEND_DIST.resolve())):
            return FileResponse(candidate)
        return FileResponse(index_file)
    return {"message": "SupplyOS API is running. Build frontend/dist or run Vite dev server on port 5173."}
