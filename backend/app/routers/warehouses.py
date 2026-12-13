from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import DemandHistory, InventoryRecord, Order, Warehouse
from app.services.risk_engine import evaluate_inventory_risks
from app.services.supply_brain import predict_stockout_probabilities

router = APIRouter(prefix="/api/warehouses", tags=["Warehouses"])


@router.get("")
def list_warehouses(db: Session = Depends(get_db)):
    warehouses = db.query(Warehouse).order_by(Warehouse.id.asc()).all()
    out = []
    for w in warehouses:
        used = int(
            db.query(func.sum(InventoryRecord.quantity_on_hand))
            .filter(InventoryRecord.warehouse_id == w.id, InventoryRecord.is_active == True)
            .scalar()
            or 0
        )
        out.append({
            "id": w.id,
            "code": w.code,
            "name": w.name,
            "city": w.city,
            "country": w.country,
            "address": w.address,
            "capacity_units": w.capacity_units,
            "storage_cost_per_unit": w.storage_cost_per_unit,
            "latitude": w.latitude,
            "longitude": w.longitude,
            "dock_count": w.dock_count,
            "is_active": w.is_active,
            "used_units": used,
            "utilization_pct": round(used / max(1, w.capacity_units) * 100.0, 1),
        })
    return out


@router.get("/scene")
def get_warehouse_scene_data(db: Session = Depends(get_db)):
    """
    Unified 3D scene payload directly backed by SQLite warehouses, inventory racks,
    active shipments, docks, and cached ML stockout risk / restock recommendations.
    """
    warehouses = db.query(Warehouse).order_by(Warehouse.id.asc()).all()
    all_risks = predict_stockout_probabilities(db, evaluate_inventory_risks(db))
    risk_by_rec_id = {r["inventory_record_id"]: r for r in all_risks}

    cutoff_30 = date.today() - timedelta(days=30)
    hist_totals = dict(
        db.query(DemandHistory.product_id, func.sum(DemandHistory.quantity))
        .filter(DemandHistory.date >= cutoff_30)
        .group_by(DemandHistory.product_id)
        .all()
    )

    color_priority = {"red": 4, "yellow": 3, "blue": 2, "green": 1, "grey": 0}
    scene_sites = []

    for wh in warehouses:
        records = (
            db.query(InventoryRecord)
            .filter(InventoryRecord.warehouse_id == wh.id)
            .order_by(InventoryRecord.aisle, InventoryRecord.rack, InventoryRecord.level)
            .all()
        )
        racks_map: dict[str, dict] = {}
        for rec in records:
            rkey = f"{rec.aisle}-{rec.rack}"
            if rkey not in racks_map:
                racks_map[rkey] = {
                    "rack_key": f"rack:{wh.id}/{rec.aisle}/{rec.rack}",
                    "aisle": rec.aisle,
                    "rack": rec.rack,
                    "rack_color": "grey",
                    "status_label": "Empty / Inactive",
                    "total_units": 0,
                    "items": [],
                }
            rack_entry = racks_map[rkey]
            risk = risk_by_rec_id.get(rec.id)
            if rec.product_id and rec.product:
                color = risk["rack_color"] if risk else ("grey" if not rec.is_active or rec.quantity_on_hand <= 0 else "green")
                label = risk["status_label"] if risk else "Empty / Inactive"
                item_payload = {
                    "inventory_record_id": rec.id,
                    "product_id": rec.product_id,
                    "sku": rec.product.sku,
                    "name": rec.product.name,
                    "category": rec.product.category,
                    "level": rec.level,
                    "bin": rec.bin,
                    "quantity_on_hand": rec.quantity_on_hand,
                    "quantity_reserved": rec.quantity_reserved,
                    "available_quantity": max(0, rec.quantity_on_hand - rec.quantity_reserved),
                    "max_capacity": rec.max_capacity,
                    "min_stock_threshold": rec.product.min_stock_threshold,
                    "supplier_name": rec.product.supplier.name if rec.product.supplier else "Unassigned",
                    "lead_time_days": rec.product.supplier.lead_time_days if rec.product.supplier else 7,
                    "historical_30d_demand": int(hist_totals.get(rec.product_id, 0)),
                    "predicted_7d_demand": risk["forecast_7d_demand"] if risk else 0.0,
                    "predicted_30d_demand": risk["forecast_30d_demand"] if risk else 0.0,
                    "coverage_days": risk["coverage_days"] if risk else None,
                    "expected_stockout_date": str(risk["expected_stockout_date"]) if risk and risk["expected_stockout_date"] else None,
                    "rack_color": color,
                    "status_label": label,
                    "calculation_basis": risk["calculation_basis"] if risk else "inactive",
                    "recommended_reorder_qty": risk["recommended_reorder_qty"] if risk else 0,
                    "recommended_action": risk["recommendation_reason"] if risk else "Rack inactive.",
                    "plain_headline": risk["plain_headline"] if risk else "This shelf is empty.",
                    "plain_explanation": risk["plain_explanation"] if risk else "Assign a product from Inventory.",
                    "action_type": risk["action_type"] if risk else "none",
                    "supplier_id": risk["supplier_id"] if risk else None,
                    "unit_cost": rec.product.unit_cost,
                    "selling_price": rec.product.selling_price,
                    "inventory_value": round(rec.quantity_on_hand * rec.product.unit_cost, 2),
                    "stockout_probability": risk["stockout_probability"] if risk else 0.0,
                    "financial_impact": round(
                        (risk["recommended_reorder_qty"] * rec.product.unit_cost)
                        if risk and risk["recommended_reorder_qty"] > 0
                        else rec.quantity_on_hand * rec.product.unit_cost,
                        2,
                    ),
                }
                rack_entry["items"].append(item_payload)
                rack_entry["total_units"] += rec.quantity_on_hand
                if color_priority[color] > color_priority[rack_entry["rack_color"]]:
                    rack_entry["rack_color"] = color
                    rack_entry["status_label"] = label

        # Active orders & docks for visual docks/trucks in 3D scene
        orders = (
            db.query(Order)
            .filter(Order.warehouse_id == wh.id, Order.status.in_(["pending", "confirmed", "in_transit"]))
            .all()
        )
        dock_map = {d: {"dock_number": d, "status": "available", "shipment": None} for d in range(1, wh.dock_count + 1)}
        trucks = []
        for idx, ord_obj in enumerate(orders):
            shp = ord_obj.shipment
            if not shp:
                continue
            d_num = shp.dock_number if 1 <= shp.dock_number <= wh.dock_count else ((idx % wh.dock_count) + 1)
            if shp.status in ("loading", "in_transit", "scheduled"):
                if shp.status == "loading":
                    dock_map[d_num]["status"] = "occupied"
                dock_map[d_num]["shipment"] = {
                    "order_number": ord_obj.order_number,
                    "shipment_number": shp.shipment_number,
                    "direction": ord_obj.direction,
                    "status": shp.status,
                    "truck_code": shp.truck_code,
                    "cargo_qty": shp.total_cargo_qty,
                    "weight_kg": shp.total_weight_kg,
                    "destination": shp.destination,
                }
                trucks.append({
                    "truck_code": shp.truck_code,
                    "dock_number": d_num,
                    "on_site": shp.status == "loading",
                    "status": shp.status,
                    "order_number": ord_obj.order_number,
                    "direction": ord_obj.direction,
                    "cargo_qty": shp.total_cargo_qty,
                    "weight_kg": shp.total_weight_kg,
                })

        used_units = sum(r["total_units"] for r in racks_map.values())
        scene_sites.append({
            "id": wh.id,
            "code": wh.code,
            "name": wh.name,
            "city": wh.city,
            "country": wh.country,
            "capacity_units": wh.capacity_units,
            "used_units": used_units,
            "utilization_pct": round(used_units / max(1, wh.capacity_units) * 100.0, 1),
            "racks": list(racks_map.values()),
            "docks": list(dock_map.values()),
            "trucks": trucks,
        })

    return {"sites": scene_sites}


@router.get("/{warehouse_id}/racks/{aisle}/{rack}")
def get_rack_detail(warehouse_id: int, aisle: str, rack: int, db: Session = Depends(get_db)):
    scene = get_warehouse_scene_data(db)
    site = next((s for s in scene["sites"] if s["id"] == warehouse_id), None)
    if not site:
        raise HTTPException(status_code=404, detail="Warehouse not found")
    rack_obj = next((r for r in site["racks"] if r["aisle"].upper() == aisle.upper() and r["rack"] == rack), None)
    if not rack_obj:
        raise HTTPException(status_code=404, detail="Rack not found")
    return {"warehouse": {"id": site["id"], "code": site["code"], "name": site["name"]}, "rack": rack_obj}
