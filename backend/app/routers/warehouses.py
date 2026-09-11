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
