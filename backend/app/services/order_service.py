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

    if req.status == "delivered" and prev_status != "delivered":
        now = utcnow()
        order.completed_at = now
        if shipment:
            shipment.status = "delivered"
            shipment.delivered_at = now
            if not shipment.dispatched_at:
                shipment.dispatched_at = now

        # Convert committed PO into completed expense or record sales revenue
        if order.direction == "inbound":
            committed = (
                db.query(FinancialTransaction)
                .filter(FinancialTransaction.order_id == order.id, FinancialTransaction.tx_type == "committed_po")
                .all()
            )
            if committed:
                for tx in committed:
                    tx.tx_type = "purchase_expense"
                    tx.status = "completed"
                    tx.tx_date = date.today()
            else:
                total_cost = sum(it.quantity * it.product.unit_cost for it in order.items)
                if total_cost > 0:
                    db.add(
                        FinancialTransaction(
                            tx_type="purchase_expense",
                            status="completed",
                            amount=round(total_cost, 2),
                            currency="INR",
                            category="inventory_purchase",
                            warehouse_id=order.warehouse_id,
                            order_id=order.id,
                            reference=order.order_number,
                            description=f"Completed inbound restock {order.order_number}",
                            tx_date=date.today(),
                        )
                    )
        else:
            for it in order.items:
                rev = to_float_money(Decimal(int(it.quantity)) * to_money(it.product.selling_price))
                if rev > 0:
                    db.add(
                        FinancialTransaction(
                            tx_type="sales_revenue",
                            status="completed",
                            amount=rev,
                            currency="INR",
                            category="product_sales",
                            warehouse_id=order.warehouse_id,
                            product_id=it.product_id,
                            order_id=order.id,
                            reference=order.order_number,
                            description=f"Sales revenue for {it.product.sku} x{it.quantity}",
                            tx_date=date.today(),
                        )
                    )

        # Record observed supplier lead-time when inbound order completes
        if order.direction == "inbound" and order.supplier_id:
            actual_lt = max(1, (now.date() - order.created_at.date()).days) if order.created_at else 5
            exp_lt = order.supplier.lead_time_days if order.supplier else 7
            for item in order.items:
                db.add(
                    SupplierLeadTimeRecord(
                        supplier_id=order.supplier_id,
                        product_id=item.product_id,
                        expected_days=exp_lt,
                        actual_days=actual_lt,
                        source="observed",
                    )
                )

        for item in order.items:
            inv = (
                db.query(InventoryRecord)
                .filter(InventoryRecord.warehouse_id == order.warehouse_id, InventoryRecord.product_id == item.product_id)
                .first()
            )
            if order.direction == "inbound":
                if not inv:
                    inv = InventoryRecord(
                        warehouse_id=order.warehouse_id,
                        product_id=item.product_id,
                        aisle="D",
                        rack=4,
                        level=1,
                        bin=1,
                        quantity_on_hand=0,
                        quantity_reserved=0,
                        max_capacity=500,
                        is_active=True,
                    )
                    db.add(inv)
                    db.flush()
                inv.quantity_on_hand += item.quantity
                inv.is_active = True
                inv.updated_at = now
                db.add(
                    StockMovement(
                        warehouse_id=order.warehouse_id,
                        product_id=item.product_id,
                        inventory_record_id=inv.id,
                        movement_type="inbound",
                        quantity_delta=item.quantity,
                        quantity_after=inv.quantity_on_hand,
                        reference=order.order_number,
                        notes=f"Inbound shipment {shipment.shipment_number if shipment else ''} delivered",
                    )
                )
            else:
                if not inv or inv.quantity_on_hand < item.quantity:
                    raise ValueError(f"Insufficient physical stock for product {item.product_id} to complete outbound delivery")
                inv.quantity_on_hand -= item.quantity
                inv.quantity_reserved = max(0, inv.quantity_reserved - item.quantity)
                inv.updated_at = now
                db.add(
                    StockMovement(
                        warehouse_id=order.warehouse_id,
                        product_id=item.product_id,
                        inventory_record_id=inv.id,
                        movement_type="outbound",
                        quantity_delta=-item.quantity,
                        quantity_after=inv.quantity_on_hand,
                        reference=order.order_number,
                        notes=f"Outbound shipment {shipment.shipment_number if shipment else ''} delivered",
                    )
                )
                if inv.quantity_on_hand == 0:
                    db.add(
                        StockoutEvent(
                            warehouse_id=order.warehouse_id,
                            product_id=item.product_id,
                            event_date=date.today(),
                            unmet_units=0,
                            source="observed",
                        )
                    )
            snap = db.query(InventorySnapshot).filter_by(warehouse_id=order.warehouse_id, product_id=item.product_id, snapshot_date=date.today()).first()
            if snap:
                snap.quantity_on_hand = inv.quantity_on_hand
                snap.quantity_reserved = inv.quantity_reserved
                snap.stockout_occurred = snap.stockout_occurred or (inv.quantity_on_hand == 0)
            else:
                db.add(
                    InventorySnapshot(
                        warehouse_id=order.warehouse_id,
                        product_id=item.product_id,
                        snapshot_date=date.today(),
                        quantity_on_hand=inv.quantity_on_hand,
                        quantity_reserved=inv.quantity_reserved,
                        incoming_qty=0,
                        daily_demand=item.quantity if order.direction == "outbound" else 0,
                        stockout_occurred=(inv.quantity_on_hand == 0),
                        source="observed",
                    )
                )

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


def serialize_order(order: Order) -> dict:
    return {
        "id": order.id,
        "order_number": order.order_number,
        "direction": order.direction,
        "warehouse_id": order.warehouse_id,
        "warehouse_name": order.warehouse.name if order.warehouse else "",
        "supplier_id": order.supplier_id,
        "counterpart_name": order.counterpart_name,
        "destination_city": order.destination_city,
        "destination_country": order.destination_country,
        "status": order.status,
        "priority": order.priority,
        "expected_date": order.expected_date,
        "completed_at": order.completed_at,
        "notes": order.notes,
        "is_demo": order.is_demo,
        "created_at": order.created_at,
        "items": [
            {
                "id": it.id,
                "product_id": it.product_id,
                "sku": it.product.sku,
                "product_name": it.product.name,
                "quantity": it.quantity,
                "unit_weight_kg": it.unit_weight_kg,
                "total_weight_kg": round(it.quantity * it.unit_weight_kg, 2),
            }
            for it in order.items
        ],
        "shipment": (
            {
                "id": order.shipment.id,
                "shipment_number": order.shipment.shipment_number,
                "carrier": order.shipment.carrier,
                "dock_number": order.shipment.dock_number,
                "truck_code": order.shipment.truck_code,
                "total_cargo_qty": order.shipment.total_cargo_qty,
                "total_weight_kg": order.shipment.total_weight_kg,
                "status": order.shipment.status,
                "destination": order.shipment.destination,
                "eta_date": order.shipment.eta_date,
                "dispatched_at": order.shipment.dispatched_at,
                "delivered_at": order.shipment.delivered_at,
            }
            if order.shipment
            else None
        ),
    }
