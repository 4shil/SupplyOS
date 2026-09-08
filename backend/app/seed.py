from datetime import date, datetime, timedelta, timezone
import numpy as np
from sqlalchemy.orm import Session

from app.models import (
    AnomalyAlert,
    AnomalyModelRun,
    ApprovalRequest,
    AuditLog,
    AutopilotConfig,
    AutopilotDecision,
    BudgetPeriod,
    DemandHistory,
    FinancialTransaction,
    ForecastModelRun,
    ForecastPoint,
    InventoryRecord,
    InventorySnapshot,
    Order,
    OrderItem,
    Product,
    PurchaseOrderDraft,
    RiskModelRun,
    Shipment,
    StockMovement,
    StockTransferRequest,
    StockoutEvent,
    Supplier,
    SupplierLeadTimeRecord,
    TrainingJob,
    Warehouse,
    Workflow,
    WorkflowExecution,
    WorkflowNodeLog,
)
from app.services.workflow_engine import ensure_prebuilt_workflows


def clear_all_tables(db: Session, *, keep_workflows: bool = False) -> None:
    """Delete all application tables in strict child-to-parent foreign-key order."""
    tables = [
        AuditLog,
        AutopilotDecision,
        AutopilotConfig,
        ApprovalRequest,
        WorkflowNodeLog,
        WorkflowExecution,
    ]
    if not keep_workflows:
        tables.append(Workflow)
    tables.extend([
        AnomalyAlert,
        AnomalyModelRun,
        RiskModelRun,
        StockTransferRequest,
        PurchaseOrderDraft,
        FinancialTransaction,
        BudgetPeriod,
        ForecastPoint,
        ForecastModelRun,
        TrainingJob,
        InventorySnapshot,
        StockoutEvent,
        SupplierLeadTimeRecord,
        Shipment,
        OrderItem,
        Order,
        StockMovement,
        DemandHistory,
        InventoryRecord,
        Product,
        Supplier,
        Warehouse,
    ])
    for tbl in tables:
        db.query(tbl).delete(synchronize_session=False)
    db.commit()
