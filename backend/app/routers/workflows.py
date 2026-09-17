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


def _serialize_workflow(wf: Workflow) -> dict:
    last_exec = (
        sorted(wf.executions, key=lambda e: e.id, reverse=True)[0]
        if wf.executions
        else None
    )
    return {
        "id": wf.id,
        "slug": wf.slug,
        "name": wf.name,
        "description": wf.description,
        "template_key": wf.template_key,
        "is_active": wf.is_active,
        "schedule_cron": wf.schedule_cron,
        "trigger_type": wf.trigger_type,
        "nodes": json.loads(wf.nodes_json),
        "edges": json.loads(wf.edges_json),
        "last_execution": (
            {
                "id": last_exec.id,
                "status": last_exec.status,
                "summary": last_exec.summary,
                "started_at": last_exec.started_at,
            }
            if last_exec
            else None
        ),
        "updated_at": wf.updated_at,
    }
