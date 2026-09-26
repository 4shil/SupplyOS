from datetime import date, timedelta

from app.models import InventoryRecord, Product, StockMovement, Warehouse
from app.schemas import OrderCreate, OrderItemInput, OrderStatusUpdate, ProductCreate, StockAdjustmentRequest
from app.services.inventory_service import (
    adjust_stock,
    create_product_with_location,
    delete_product,
    export_inventory_csv,
    import_inventory_csv,
)
from app.services.order_service import create_order_with_shipment, update_order_status


def test_seed_counts(test_db):
    db, _ = test_db
    assert db.query(Warehouse).count() == 3
    assert db.query(Product).count() == 50
