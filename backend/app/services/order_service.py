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
    wh = db.query(Warehouse).filter(Warehouse.id == payload.warehouse_id).first()
    if not wh:
        raise ValueError(f"Warehouse {payload.warehouse_id} not found")

    total_qty = 0
    total_weight = 0.0
    total_purchase_cost = Decimal("0.00")
    line_records: list[tuple[Product, int]] = []

    for item_in in payload.items:
        prod = db.query(Product).filter(Product.id == item_in.product_id).first()
        if not prod or prod.is_archived:
            raise ValueError(f"Active product {item_in.product_id} not found")

        if payload.direction == "outbound":
            inv = (
                db.query(InventoryRecord)
                .filter(InventoryRecord.warehouse_id == payload.warehouse_id, InventoryRecord.product_id == prod.id)
                .first()
            )
            available = (inv.quantity_on_hand - inv.quantity_reserved) if inv else 0
            if available < item_in.quantity:
                db.add(
                    StockoutEvent(
                        warehouse_id=payload.warehouse_id,
                        product_id=prod.id,
                        event_date=date.today(),
                        unmet_units=max(0, item_in.quantity - max(0, available)),
                        source="observed",
                    )
                )
                db.commit()
                raise ValueError(
                    f"Insufficient available stock for {prod.sku} at {wh.code} (available: {available}, requested: {item_in.quantity})"
                )

        total_qty += item_in.quantity
        total_weight += item_in.quantity * prod.unit_weight_kg
        total_purchase_cost += Decimal(int(item_in.quantity)) * to_money(prod.unit_cost)
        line_records.append((prod, item_in.quantity))

    if payload.direction == "inbound" and enforce_budget and total_purchase_cost > Decimal("0.00"):
        avail_budget = get_available_budget_decimal(db)
        if total_purchase_cost > avail_budget + Decimal("0.01"):
            raise ValueError(
                f"Inbound purchase total (₹{to_float_money(total_purchase_cost):,.2f}) exceeds active available budget (₹{to_float_money(avail_budget):,.2f}). Increase budget or reduce order quantity."
            )

    order_num = f"ORD-{uuid.uuid4().hex[:6].upper()}"
    order = Order(
        order_number=order_num,
        direction=payload.direction,
        warehouse_id=payload.warehouse_id,
        supplier_id=payload.supplier_id,
        counterpart_name=payload.counterpart_name.strip(),
        destination_city=payload.destination_city.strip(),
        destination_country=payload.destination_country.strip(),
        status="pending",
        priority=payload.priority,
        expected_date=payload.expected_date,
        notes=payload.notes.strip(),
        is_demo=False,
    )
    db.add(order)
    db.flush()

    for prod, qty in line_records:
        if payload.direction == "outbound":
            inv = (
                db.query(InventoryRecord)
                .filter(InventoryRecord.warehouse_id == payload.warehouse_id, InventoryRecord.product_id == prod.id)
                .first()
            )
            inv.quantity_reserved += qty

        db.add(
            OrderItem(
                order_id=order.id,
                product_id=prod.id,
                quantity=qty,
                unit_weight_kg=prod.unit_weight_kg,
            )
        )

    if payload.direction == "inbound" and total_purchase_cost > Decimal("0.00"):
        db.add(
            FinancialTransaction(
                tx_type="committed_po",
                status="committed",
                amount=to_float_money(total_purchase_cost),
                currency="INR",
                category="inventory_purchase",
                warehouse_id=payload.warehouse_id,
                order_id=order.id,
                reference=order.order_number,
                description=f"Committed inbound purchase order {order.order_number} ({payload.counterpart_name})",
                tx_date=date.today(),
            )
        )

    shipment = Shipment(
        order_id=order.id,
        shipment_number=f"SHP-{uuid.uuid4().hex[:6].upper()}",
        carrier=payload.carrier.strip(),
        dock_number=payload.dock_number,
        truck_code=payload.truck_code.strip().upper(),
        total_cargo_qty=total_qty,
        total_weight_kg=round(total_weight, 2),
        status="scheduled",
        destination=f"{payload.destination_city}, {payload.destination_country}".strip(", "),
        eta_date=payload.expected_date,
    )
    db.add(shipment)
    db.add(
        AuditLog(
            actor="user",
            action=f"order_{order.status}",
            entity_type="order",
            entity_id=str(order.id),
            summary=f"Order {order.order_number} ({order.direction}) moved to {order.status}",
        )
    )
    db.commit()
    db.refresh(order)
    try:
        from app.services.scheduler_service import dispatch_event_workflows
        dispatch_event_workflows(db, "new_order", event_tag=order.order_number)
    except Exception:
        pass
    return order


def update_order_status(db: Session, order_id: int, req: OrderStatusUpdate) -> Order:
    """
    Transition order/shipment status inside a single database transaction.
    When an order is marked 'delivered', inventory is automatically updated:
      - inbound: adds quantities to warehouse inventory and logs StockMovement
      - outbound: deducts quantities (and releases reservation) and logs StockMovement
    If an outbound order is cancelled before delivery, reserved stock is released.
    """
    acquire_write_lock(db)
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise ValueError(f"Order {order_id} not found")

    prev_status = order.status
    if prev_status in ("delivered", "cancelled") and req.status != prev_status:
        raise ValueError(f"Cannot change status of an already {prev_status} order")

    order.status = req.status
    order.updated_at = utcnow()
    shipment = order.shipment

    if req.shipment_status and shipment:
        shipment.status = req.shipment_status

    if req.status == "in_transit" and shipment:
        shipment.status = req.shipment_status or "in_transit"
        if not shipment.dispatched_at:
            shipment.dispatched_at = utcnow()

    if req.status == "cancelled":
        if order.direction == "outbound":
            for item in order.items:
                inv = (
                    db.query(InventoryRecord)
                    .filter(InventoryRecord.warehouse_id == order.warehouse_id, InventoryRecord.product_id == item.product_id)
                    .first()
                )
                if inv:
                    inv.quantity_reserved = max(0, inv.quantity_reserved - item.quantity)
        if shipment:
            shipment.status = "delayed"
        db.query(FinancialTransaction).filter(
            FinancialTransaction.order_id == order.id,
            FinancialTransaction.status == "committed",
        ).update({"status": "cancelled"})
