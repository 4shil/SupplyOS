from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import CopilotConfigIn, CopilotConfigOut, CopilotQueryIn, CopilotQueryOut
from app.services.copilot_service import ask_copilot, get_public_copilot_config, save_copilot_config

router = APIRouter(prefix="/api/copilot", tags=["AI Copilot"])


@router.get("/config", response_model=CopilotConfigOut)
def read_copilot_config():
    return get_public_copilot_config()


@router.put("/config", response_model=CopilotConfigOut)
def update_copilot_config(payload: CopilotConfigIn):
    return save_copilot_config(payload.api_endpoint, payload.api_key, payload.model)


@router.post("/query", response_model=CopilotQueryOut)
async def query_copilot(payload: CopilotQueryIn, db: Session = Depends(get_db)):
    return await ask_copilot(
        db,
        payload.question,
        warehouse_id=payload.warehouse_id,
        page_context=payload.page_context,
        history=payload.history,
    )
