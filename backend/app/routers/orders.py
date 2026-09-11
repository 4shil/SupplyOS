from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Order
from app.schemas import OrderCreate, OrderStatusUpdate
from app.services.order_service import create_order_with_shipment, serialize_order, update_order_status

router = APIRouter(prefix="/api/orders", tags=["Orders & Cargo"])


@router.get("")
def list_orders(
    warehouse_id: Optional[int] = Query(default=None),
    direction: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(Order).order_by(Order.created_at.desc())
    if warehouse_id is not None:
        q = q.filter(Order.warehouse_id == warehouse_id)
    if direction and direction != "all":
        q = q.filter(Order.direction == direction)
    if status and status != "all":
        q = q.filter(Order.status == status)
    return [serialize_order(o) for o in q.all()]


@router.post("", status_code=201)
def create_order_endpoint(payload: OrderCreate, db: Session = Depends(get_db)):
    try:
        order = create_order_with_shipment(db, payload)
        return serialize_order(order)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/{order_id}/status")
def update_order_status_endpoint(order_id: int, req: OrderStatusUpdate, db: Session = Depends(get_db)):
    try:
        order = update_order_status(db, order_id, req)
        return serialize_order(order)
    except ValueError as exc:
        raise HTTPException(status_code=404 if "not found" in str(exc).lower() else 400, detail=str(exc))
