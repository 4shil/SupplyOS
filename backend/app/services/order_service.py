import uuid
from datetime import date
from decimal import Decimal
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    FinancialTransaction,
    InventoryRecord,
    InventorySnapshot,
    Order,
    OrderItem,
    Product,
    Shipment,
    StockMovement,
    StockoutEvent,
    SupplierLeadTimeRecord,
    Warehouse,
    utcnow,
)
from app.schemas import OrderCreate, OrderStatusUpdate
from app.services.finance_service import get_available_budget_decimal
from app.services.security import acquire_write_lock, to_float_money, to_money


def create_order_with_shipment(db: Session, payload: OrderCreate, *, enforce_budget: bool = True) -> Order:
    acquire_write_lock(db)
