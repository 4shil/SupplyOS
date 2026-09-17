import json
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ApprovalRequest, Workflow, WorkflowExecution, utcnow
from app.services.workflow_engine import (
    NODE_CATALOG,
    cancel_workflow_execution,
    decide_approval_request,
    ensure_prebuilt_workflows,
    execute_workflow,
    pause_workflow_execution,
    resume_paused_execution,
    validate_workflow_graph,
)

router = APIRouter(prefix="/api/workflows", tags=["SupplyFlow Automations"])


class WorkflowSaveIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    trigger_type: str = Field(default="manual")
    schedule_cron: Optional[str] = None
    is_active: bool = True
    nodes: list[dict]
    edges: list[dict]


class WorkflowExecuteIn(BaseModel):
    trigger_source: str = Field(default="manual")
    idempotency_key: Optional[str] = None


class ApprovalDecisionIn(BaseModel):
    approve: bool
