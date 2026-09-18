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
