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
    risk_by_rec = {r["inventory_record_id"]: r for r in risks}

    query = db.query(InventoryRecord)
    if warehouse_id is not None:
        query = query.filter(InventoryRecord.warehouse_id == warehouse_id)
    records = query.order_by(InventoryRecord.warehouse_id, InventoryRecord.aisle, InventoryRecord.rack, InventoryRecord.level).all()

    out = []
    for rec in records:
        prod = rec.product
        if prod and prod.is_archived:
            continue
        risk = risk_by_rec.get(rec.id)
        wh = rec.warehouse
        supplier = prod.supplier if prod else None
        available = max(0, rec.quantity_on_hand - rec.quantity_reserved)
        out.append(
            {
                "id": rec.id,
                "warehouse_id": rec.warehouse_id,
                "warehouse_code": wh.code,
                "warehouse_name": wh.name,
                "product_id": rec.product_id,
                "sku": prod.sku if prod else None,
                "product_name": prod.name if prod else None,
                "category": prod.category if prod else None,
                "unit": prod.unit if prod else None,
                "unit_weight_kg": prod.unit_weight_kg if prod else None,
                "unit_cost": to_float_money(prod.unit_cost) if prod else None,
                "selling_price": to_float_money(prod.selling_price) if prod else None,
                "min_order_qty": prod.min_order_qty if prod else None,
                "min_stock_threshold": prod.min_stock_threshold if prod else None,
                "safety_stock": prod.safety_stock if prod else None,
                "supplier_id": prod.supplier_id if prod else None,
                "supplier_name": supplier.name if supplier else None,
                "supplier_lead_time_days": supplier.lead_time_days if supplier else None,
                "aisle": rec.aisle,
                "rack": rec.rack,
                "level": rec.level,
                "bin": rec.bin,
                "quantity_on_hand": rec.quantity_on_hand,
                "quantity_reserved": rec.quantity_reserved,
                "available_quantity": available,
                "max_capacity": rec.max_capacity,
                "is_active": rec.is_active,
                "is_demo": prod.is_demo if prod else False,
                "is_archived": prod.is_archived if prod else False,
                "status_color": risk["rack_color"] if risk else "grey",
                "status_label": risk["status_label"] if risk else "Empty / Inactive",
                "updated_at": rec.updated_at,
            }
        )
    return out


def create_product_with_location(db: Session, payload: ProductCreate) -> Product:
    if db.query(Product).filter(Product.sku == payload.sku.strip()).first():
        raise ValueError(f"SKU '{payload.sku}' already exists")

    wh_id = payload.warehouse_id
    if wh_id is None:
        wh = db.query(Warehouse).order_by(Warehouse.id.asc()).first()
        if not wh:
            raise ValueError("No warehouse exists")
        wh_id = wh.id
    else:
        wh = db.query(Warehouse).filter(Warehouse.id == wh_id).first()
        if not wh:
            raise ValueError(f"Warehouse {wh_id} not found")

    if payload.supplier_id is not None:
        if not db.query(Supplier).filter(Supplier.id == payload.supplier_id).first():
            raise ValueError(f"Supplier {payload.supplier_id} not found")

    existing_slot = (
        db.query(InventoryRecord)
        .filter(
            InventoryRecord.warehouse_id == wh_id,
            InventoryRecord.aisle == payload.aisle.upper(),
            InventoryRecord.rack == payload.rack,
            InventoryRecord.level == payload.level,
            InventoryRecord.bin == payload.bin,
        )
        .first()
    )
    if existing_slot and existing_slot.product_id is not None:
        raise ValueError(f"Location {payload.aisle}{payload.rack}-L{payload.level}B{payload.bin} is already occupied")

    product = Product(
        sku=payload.sku.strip().upper(),
        name=payload.name.strip(),
        category=payload.category.strip().lower(),
        unit=payload.unit.strip(),
        unit_weight_kg=payload.unit_weight_kg,
        unit_cost=payload.unit_cost,
        selling_price=payload.selling_price,
        min_order_qty=payload.min_order_qty,
        min_stock_threshold=payload.min_stock_threshold,
        safety_stock=payload.safety_stock,
        supplier_id=payload.supplier_id,
        is_demo=False,
    )
    db.add(product)
    db.flush()

    if existing_slot:
        existing_slot.product_id = product.id
        existing_slot.quantity_on_hand = payload.initial_quantity
        existing_slot.max_capacity = payload.max_capacity
        existing_slot.is_active = True
        existing_slot.updated_at = utcnow()
        inv = existing_slot
    else:
        inv = InventoryRecord(
            warehouse_id=wh_id,
            product_id=product.id,
            aisle=payload.aisle.upper(),
            rack=payload.rack,
            level=payload.level,
            bin=payload.bin,
            quantity_on_hand=payload.initial_quantity,
            quantity_reserved=0,
            max_capacity=payload.max_capacity,
            is_active=True,
        )
        db.add(inv)
        db.flush()

    if payload.initial_quantity > 0:
        db.add(
            StockMovement(
                warehouse_id=wh_id,
                product_id=product.id,
                inventory_record_id=inv.id,
                movement_type="inbound",
                quantity_delta=payload.initial_quantity,
                quantity_after=payload.initial_quantity,
                reference="INITIAL-STOCK",
                notes="Initial stock created with product",
                is_demo=False,
            )
        )

    db.commit()
    db.refresh(product)
    return product


def update_product(db: Session, product_id: int, payload: ProductUpdate) -> Product:
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise ValueError(f"Product {product_id} not found")
    data = payload.model_dump(exclude_unset=True)
    if "supplier_id" in data and data["supplier_id"] is not None:
        if not db.query(Supplier).filter(Supplier.id == data["supplier_id"]).first():
            raise ValueError(f"Supplier {data['supplier_id']} not found")
    for k, v in data.items():
        setattr(product, k, v)
    product.updated_at = utcnow()
    db.commit()
    db.refresh(product)
    return product


def delete_product(db: Session, product_id: int) -> dict:
    """
    Safely archive products referenced by orders, financial transactions, or PO drafts
    so historical audit & accounting records remain intact. Unreferenced products delete cleanly.
    """
    acquire_write_lock(db)
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise ValueError(f"Product {product_id} not found")

    has_history = (
        db.query(OrderItem).filter(OrderItem.product_id == product_id).first() is not None
        or db.query(FinancialTransaction).filter(FinancialTransaction.product_id == product_id).first() is not None
        or db.query(PurchaseOrderDraft).filter(PurchaseOrderDraft.product_id == product_id).first() is not None
        or db.query(StockTransferRequest).filter(StockTransferRequest.product_id == product_id).first() is not None
    )
    if has_history:
        product.is_archived = True
        product.updated_at = utcnow()
        for inv in db.query(InventoryRecord).filter(InventoryRecord.product_id == product_id).all():
            inv.is_active = False
            inv.updated_at = utcnow()
        db.add(
            AuditLog(
                actor="user",
                action="product_archived",
                entity_type="product",
                entity_id=str(product.id),
                summary=f"Archived product {product.sku} ({product.name}) while preserving financial & order records",
            )
        )
        db.commit()
        return {"deleted": False, "archived": True, "product_id": product_id}

    db.delete(product)
    db.commit()
    return {"deleted": True, "archived": False, "product_id": product_id}


def adjust_stock(db: Session, product_id: int, req: StockAdjustmentRequest) -> InventoryRecord:
    acquire_write_lock(db)
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product or product.is_archived:
        raise ValueError(f"Active product {product_id} not found")

    inv = (
        db.query(InventoryRecord)
        .filter(InventoryRecord.product_id == product_id, InventoryRecord.warehouse_id == req.warehouse_id)
        .first()
    )
    if not inv:
        if req.delta < 0:
            raise ValueError("Cannot remove stock from a warehouse where this product is not stored")
        inv = InventoryRecord(
            warehouse_id=req.warehouse_id,
            product_id=product_id,
            aisle=(req.aisle or "D").upper(),
            rack=req.rack or 4,
            level=req.level or 1,
            bin=req.bin or 1,
            quantity_on_hand=0,
            quantity_reserved=0,
            max_capacity=500,
            is_active=True,
        )
        db.add(inv)
        db.flush()

    next_qty = inv.quantity_on_hand + req.delta
    if next_qty < 0:
        raise ValueError(f"Insufficient stock: current {inv.quantity_on_hand}, requested delta {req.delta}")

    inv.quantity_on_hand = next_qty
    inv.is_active = True
    inv.updated_at = utcnow()

    db.add(
        StockMovement(
            warehouse_id=req.warehouse_id,
            product_id=product_id,
            inventory_record_id=inv.id,
            movement_type="adjustment_add" if req.delta >= 0 else "adjustment_remove",
            quantity_delta=req.delta,
            quantity_after=next_qty,
            reference=req.reference,
            notes=req.notes,
            is_demo=False,
        )
    )
    from datetime import date as _date
    if next_qty == 0 and req.delta < 0:
        db.add(
            StockoutEvent(
                warehouse_id=req.warehouse_id,
                product_id=product_id,
                event_date=_date.today(),
                unmet_units=abs(req.delta),
                source="observed",
            )
        )
    snap = db.query(InventorySnapshot).filter_by(warehouse_id=req.warehouse_id, product_id=product_id, snapshot_date=_date.today()).first()
    if snap:
        snap.quantity_on_hand = next_qty
        snap.stockout_occurred = snap.stockout_occurred or (next_qty <= 0)
    else:
        db.add(
            InventorySnapshot(
                warehouse_id=req.warehouse_id,
                product_id=product_id,
                snapshot_date=_date.today(),
                quantity_on_hand=next_qty,
                quantity_reserved=inv.quantity_reserved,
                incoming_qty=0,
                daily_demand=max(0, -req.delta) if req.delta < 0 else 0,
                stockout_occurred=(next_qty <= 0),
                source="observed",
            )
        )
    db.commit()
    db.refresh(inv)
    try:
        from app.services.scheduler_service import dispatch_event_workflows
        dispatch_event_workflows(db, "stock_changed", event_tag=product.sku)
    except Exception:
        pass
    return inv


def assign_rack_location(db: Session, product_id: int, req: LocationAssignRequest) -> InventoryRecord:
    inv = (
        db.query(InventoryRecord)
        .filter(InventoryRecord.product_id == product_id)
        .first()
    )
    if not inv:
        raise ValueError(f"No inventory record found for product {product_id}")

    conflict = (
        db.query(InventoryRecord)
        .filter(
            InventoryRecord.id != inv.id,
            InventoryRecord.warehouse_id == req.warehouse_id,
            InventoryRecord.aisle == req.aisle.upper(),
            InventoryRecord.rack == req.rack,
            InventoryRecord.level == req.level,
            InventoryRecord.bin == req.bin,
            InventoryRecord.product_id.isnot(None),
        )
        .first()
    )
    if conflict:
        raise ValueError(f"Target rack slot {req.aisle.upper()}{req.rack}-L{req.level}B{req.bin} is occupied")

    inv.warehouse_id = req.warehouse_id
    inv.aisle = req.aisle.upper()
    inv.rack = req.rack
    inv.level = req.level
    inv.bin = req.bin
    inv.max_capacity = req.max_capacity
    inv.updated_at = utcnow()
    db.commit()
    db.refresh(inv)
    try:
        from app.services.scheduler_service import dispatch_event_workflows
        dispatch_event_workflows(db, "stock_changed", event_tag=product.sku)
    except Exception:
        pass
    return inv


def export_inventory_csv(db: Session) -> str:
    rows = list_inventory_enriched(db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "sku",
            "name",
            "category",
            "unit",
            "unit_weight_kg",
            "warehouse_code",
            "aisle",
            "rack",
            "level",
            "bin",
            "quantity_on_hand",
            "quantity_reserved",
            "min_stock_threshold",
            "safety_stock",
            "supplier_name",
        ]
    )
    for r in rows:
        if not r["sku"]:
            continue
        writer.writerow(
            [
                r["sku"],
                r["product_name"],
                r["category"],
                r["unit"],
                r["unit_weight_kg"],
                r["warehouse_code"],
                r["aisle"],
                r["rack"],
                r["level"],
                r["bin"],
                r["quantity_on_hand"],
                r["quantity_reserved"],
                r["min_stock_threshold"],
                r["safety_stock"],
                r["supplier_name"] or "",
            ]
        )
    return buf.getvalue()


def import_inventory_csv(db: Session, csv_text: str) -> dict:
    reader = csv.DictReader(io.StringIO(csv_text))
    if not reader.fieldnames:
        raise ValueError("Empty CSV file")
    required = {"sku", "name", "category", "quantity_on_hand"}
    missing = required - set(f.strip() for f in reader.fieldnames)
    if missing:
        raise ValueError(f"Missing required CSV columns: {', '.join(sorted(missing))}")

    warehouses = {w.code.upper(): w for w in db.query(Warehouse).all()}
    default_wh = next(iter(warehouses.values()), None)
    if not default_wh:
        raise ValueError("No warehouses initialized in database")

    suppliers = {s.name.lower(): s for s in db.query(Supplier).all()}
    created = 0
    updated = 0

    for idx, row in enumerate(reader, start=1):
        sku = (row.get("sku") or "").strip().upper()
        if not sku:
            continue
        qty = int(float(row.get("quantity_on_hand") or 0))
        wh_code = (row.get("warehouse_code") or "").strip().upper()
        wh = warehouses.get(wh_code, default_wh)
        sup_name = (row.get("supplier_name") or "").strip().lower()
        sup = suppliers.get(sup_name)

        prod = db.query(Product).filter(Product.sku == sku).first()
        if prod:
            prod.name = (row.get("name") or prod.name).strip()
            prod.category = (row.get("category") or prod.category).strip().lower()
            prod.min_stock_threshold = int(float(row.get("min_stock_threshold") or prod.min_stock_threshold))
            prod.safety_stock = int(float(row.get("safety_stock") or prod.safety_stock))
            inv = db.query(InventoryRecord).filter(InventoryRecord.product_id == prod.id, InventoryRecord.warehouse_id == wh.id).first()
            if inv:
                delta = qty - inv.quantity_on_hand
                inv.quantity_on_hand = qty
                if delta != 0:
                    db.add(
                        StockMovement(
                            warehouse_id=wh.id,
                            product_id=prod.id,
                            inventory_record_id=inv.id,
                            movement_type="inbound" if delta > 0 else "outbound",
                            quantity_delta=delta,
                            quantity_after=qty,
                            reference="CSV-IMPORT",
                            notes="Updated via CSV import",
                        )
                    )
            updated += 1
        else:
            aisle = (row.get("aisle") or "D").strip().upper()[:4]
            rack = int(row.get("rack") or ((idx % 4) + 1))
            level = int(row.get("level") or 1)
            bin_num = int(row.get("bin") or ((idx % 4) + 1))
            # Find next free bin if slot is taken
            while (
                db.query(InventoryRecord)
                .filter_by(warehouse_id=wh.id, aisle=aisle, rack=rack, level=level, bin=bin_num)
                .first()
            ):
                bin_num += 1
                if bin_num > 6:
                    bin_num = 1
                    level = (level % 3) + 1
                    if level == 1:
                        rack = (rack % 4) + 1
                        if rack == 1:
                            aisle = chr(min(ord("D"), ord(aisle) + 1))
            prod = Product(
                sku=sku,
                name=(row.get("name") or sku).strip(),
                category=(row.get("category") or "consumer").strip().lower(),
                unit=(row.get("unit") or "piece").strip(),
                unit_weight_kg=float(row.get("unit_weight_kg") or 1.5),
                unit_cost=float(row.get("unit_cost") or 25.0),
                min_stock_threshold=int(float(row.get("min_stock_threshold") or 40)),
                safety_stock=int(float(row.get("safety_stock") or 25)),
                supplier_id=sup.id if sup else None,
                is_demo=False,
            )
            db.add(prod)
            db.flush()
            inv = InventoryRecord(
                warehouse_id=wh.id,
                product_id=prod.id,
                aisle=aisle,
                rack=rack,
                level=level,
                bin=bin_num,
                quantity_on_hand=qty,
                max_capacity=500,
                is_active=True,
            )
            db.add(inv)
            db.flush()
            db.add(
                StockMovement(
                    warehouse_id=wh.id,
                    product_id=prod.id,
                    inventory_record_id=inv.id,
                    movement_type="inbound",
                    quantity_delta=qty,
                    quantity_after=qty,
                    reference="CSV-IMPORT",
                    notes="Created via CSV import",
                )
            )
            created += 1

    db.commit()
    return {"created": created, "updated": updated}
