import csv
import io
from typing import Optional

from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    FinancialTransaction,
    InventoryRecord,
    InventorySnapshot,
    OrderItem,
    Product,
    PurchaseOrderDraft,
    StockMovement,
    StockTransferRequest,
    StockoutEvent,
    Supplier,
    Warehouse,
    utcnow,
)
from app.schemas import LocationAssignRequest, ProductCreate, ProductUpdate, StockAdjustmentRequest
from app.services.risk_engine import evaluate_inventory_risks
from app.services.security import acquire_write_lock, to_float_money


def list_inventory_enriched(db: Session, warehouse_id: Optional[int] = None) -> list[dict]:
    risks = evaluate_inventory_risks(db, warehouse_id=warehouse_id)
