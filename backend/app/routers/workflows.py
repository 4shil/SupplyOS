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


def _serialize_execution(ex: WorkflowExecution) -> dict:
    return {
        "id": ex.id,
        "workflow_id": ex.workflow_id,
        "workflow_name": ex.workflow.name if ex.workflow else "",
        "trigger_source": ex.trigger_source,
        "status": ex.status,
        "summary": ex.summary,
        "error_message": ex.error_message,
        "started_at": ex.started_at,
        "finished_at": ex.finished_at,
        "node_logs": [
            {
                "id": nl.id,
                "node_id": nl.node_id,
                "node_label": nl.node_label,
                "node_category": nl.node_category,
                "status": nl.status,
                "output_summary": nl.output_summary,
                "duration_ms": nl.duration_ms,
                "executed_at": nl.executed_at,
            }
            for nl in sorted(ex.node_logs, key=lambda x: x.id)
        ],
    }


@router.get("/node-catalog")
def get_node_catalog():
    return NODE_CATALOG


@router.get("")
def list_workflows(db: Session = Depends(get_db)):
    ensure_prebuilt_workflows(db)
    wfs = db.query(Workflow).order_by(Workflow.id.asc()).all()
    return [_serialize_workflow(w) for w in wfs]


@router.post("", status_code=201)
def create_workflow(payload: WorkflowSaveIn, db: Session = Depends(get_db)):
    errors = validate_workflow_graph(payload.nodes, payload.edges)
    if errors:
        raise HTTPException(status_code=400, detail="; ".join(errors))
    slug = f"wf-{uuid.uuid4().hex[:8]}"
    wf = Workflow(
        slug=slug,
        name=payload.name.strip(),
        description=payload.description.strip(),
        trigger_type=payload.trigger_type,
        schedule_cron=payload.schedule_cron,
        is_active=payload.is_active,
        nodes_json=json.dumps(payload.nodes),
        edges_json=json.dumps(payload.edges),
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)
    return _serialize_workflow(wf)


@router.put("/{workflow_id}")
def update_workflow(workflow_id: int, payload: WorkflowSaveIn, db: Session = Depends(get_db)):
    wf = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    errors = validate_workflow_graph(payload.nodes, payload.edges)
    if errors:
        raise HTTPException(status_code=400, detail="; ".join(errors))
    wf.name = payload.name.strip()
    wf.description = payload.description.strip()
    wf.trigger_type = payload.trigger_type
    wf.schedule_cron = payload.schedule_cron
    wf.is_active = payload.is_active
    wf.nodes_json = json.dumps(payload.nodes)
    wf.edges_json = json.dumps(payload.edges)
    wf.updated_at = utcnow()
    db.commit()
    db.refresh(wf)
    return _serialize_workflow(wf)


@router.post("/{workflow_id}/duplicate", status_code=201)
def duplicate_workflow(workflow_id: int, db: Session = Depends(get_db)):
    src = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    if not src:
        raise HTTPException(status_code=404, detail="Workflow not found")
    copy_wf = Workflow(
        slug=f"{src.slug}-copy-{uuid.uuid4().hex[:4]}",
        name=f"{src.name} (Copy)",
        description=src.description,
        trigger_type=src.trigger_type,
        schedule_cron=src.schedule_cron,
        is_active=False,
        nodes_json=src.nodes_json,
        edges_json=src.edges_json,
    )
    db.add(copy_wf)
    db.commit()
    db.refresh(copy_wf)
    return _serialize_workflow(copy_wf)


@router.post("/{workflow_id}/toggle")
def toggle_workflow(workflow_id: int, db: Session = Depends(get_db)):
    wf = db.query(Workflow).filter(Workflow.id == workflow_id).first()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    wf.is_active = not wf.is_active
    db.commit()
    db.refresh(wf)
    return {"id": wf.id, "is_active": wf.is_active}


@router.post("/{workflow_id}/execute")
def run_workflow_endpoint(workflow_id: int, payload: WorkflowExecuteIn = WorkflowExecuteIn(), db: Session = Depends(get_db)):
    try:
        ex = execute_workflow(
            db,
            workflow_id,
            trigger_source=payload.trigger_source,
            idempotency_key=payload.idempotency_key,
        )
        return _serialize_execution(ex)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/executions")
def list_executions(
    workflow_id: Optional[int] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    q = db.query(WorkflowExecution).order_by(WorkflowExecution.id.desc())
    if workflow_id is not None:
        q = q.filter(WorkflowExecution.workflow_id == workflow_id)
    return [_serialize_execution(ex) for ex in q.limit(limit).all()]


@router.post("/executions/{execution_id}/cancel")
def cancel_execution(execution_id: int, db: Session = Depends(get_db)):
    try:
        return _serialize_execution(cancel_workflow_execution(db, execution_id))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/executions/{execution_id}/pause")
def pause_execution(execution_id: int, db: Session = Depends(get_db)):
    try:
        return _serialize_execution(pause_workflow_execution(db, execution_id))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/executions/{execution_id}/resume")
def resume_execution(execution_id: int, db: Session = Depends(get_db)):
    try:
        return _serialize_execution(resume_paused_execution(db, execution_id))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/approvals")
def list_approvals(status: Optional[str] = Query(default=None), db: Session = Depends(get_db)):
    q = db.query(ApprovalRequest).order_by(ApprovalRequest.id.desc())
    if status and status != "all":
        q = q.filter(ApprovalRequest.status == status)
    return [
        {
            "id": a.id,
            "approval_type": a.approval_type,
            "title": a.title,
            "description": a.description,
            "status": a.status,
            "workflow_execution_id": a.workflow_execution_id,
            "estimated_cost": a.estimated_cost,
            "payload": json.loads(a.payload_json or "{}"),
            "created_at": a.created_at,
            "decided_at": a.decided_at,
        }
        for a in q.all()
    ]


@router.post("/approvals/{approval_id}/decide")
def decide_approval(approval_id: int, payload: ApprovalDecisionIn, db: Session = Depends(get_db)):
    try:
        req = decide_approval_request(db, approval_id, approve=payload.approve)
        return {"id": req.id, "status": req.status, "title": req.title}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
