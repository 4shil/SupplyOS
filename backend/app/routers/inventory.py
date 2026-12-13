from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import StockMovement, Supplier
from app.schemas import (
    LocationAssignRequest,
    ProductCreate,
    ProductUpdate,
    StockAdjustmentRequest,
)
from app.services.inventory_service import (
    adjust_stock,
    assign_rack_location,
    create_product_with_location,
    delete_product,
    export_inventory_csv,
    import_inventory_csv,
    list_inventory_enriched,
    update_product,
)

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])


@router.get("")
def get_inventory(
    warehouse_id: Optional[int] = Query(default=None),
    category: Optional[str] = Query(default=None),
    status_color: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    rows = list_inventory_enriched(db, warehouse_id=warehouse_id)
    if category and category != "all":
        rows = [r for r in rows if (r["category"] or "").lower() == category.lower()]
    if status_color and status_color != "all":
        rows = [r for r in rows if r["status_color"] == status_color]
    if search:
        q = search.strip().lower()
        rows = [
            r
            for r in rows
            if q in (r["sku"] or "").lower()
            or q in (r["product_name"] or "").lower()
            or q in (r["supplier_name"] or "").lower()
        ]
    return rows


@router.get("/suppliers")
def get_suppliers(db: Session = Depends(get_db)):
    return db.query(Supplier).order_by(Supplier.name.asc()).all()


@router.post("/products", status_code=201)
def create_product_endpoint(payload: ProductCreate, db: Session = Depends(get_db)):
    try:
        prod = create_product_with_location(db, payload)
        return {"id": prod.id, "sku": prod.sku, "name": prod.name}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/products/{product_id}")
def update_product_endpoint(product_id: int, payload: ProductUpdate, db: Session = Depends(get_db)):
    try:
        prod = update_product(db, product_id, payload)
        return {"id": prod.id, "sku": prod.sku, "name": prod.name}
    except ValueError as exc:
        raise HTTPException(status_code=404 if "not found" in str(exc).lower() else 400, detail=str(exc))


@router.delete("/products/{product_id}")
def delete_product_endpoint(product_id: int, db: Session = Depends(get_db)):
    try:
        return delete_product(db, product_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/products/{product_id}/adjust")
def adjust_stock_endpoint(product_id: int, req: StockAdjustmentRequest, db: Session = Depends(get_db)):
    try:
        inv = adjust_stock(db, product_id, req)
        return {"product_id": product_id, "warehouse_id": inv.warehouse_id, "quantity_on_hand": inv.quantity_on_hand}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/products/{product_id}/assign-location")
def assign_location_endpoint(product_id: int, req: LocationAssignRequest, db: Session = Depends(get_db)):
    try:
        inv = assign_rack_location(db, product_id, req)
        return {
            "product_id": product_id,
            "warehouse_id": inv.warehouse_id,
            "location": f"{inv.aisle}{inv.rack}-L{inv.level}B{inv.bin}",
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/movements")
def get_movements(
    warehouse_id: Optional[int] = Query(default=None),
    product_id: Optional[int] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(StockMovement).order_by(StockMovement.created_at.desc())
    if warehouse_id is not None:
        q = q.filter(StockMovement.warehouse_id == warehouse_id)
    if product_id is not None:
        q = q.filter(StockMovement.product_id == product_id)
    return [
        {
            "id": m.id,
            "warehouse_id": m.warehouse_id,
            "warehouse_name": m.warehouse.name,
            "product_id": m.product_id,
            "sku": m.product.sku,
            "product_name": m.product.name,
            "movement_type": m.movement_type,
            "quantity_delta": m.quantity_delta,
            "quantity_after": m.quantity_after,
            "reference": m.reference,
            "notes": m.notes,
            "is_demo": m.is_demo,
            "created_at": m.created_at,
        }
        for m in q.limit(limit).all()
    ]


@router.get("/export.csv")
def export_csv_endpoint(db: Session = Depends(get_db)):
    csv_data = export_inventory_csv(db)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=supplyos_inventory.csv"},
    )


@router.post("/import.csv")
async def import_csv_endpoint(file: UploadFile = File(...), db: Session = Depends(get_db)):
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
        result = import_inventory_csv(db, text)
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid CSV file: {exc}")
