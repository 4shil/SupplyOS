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


def test_product_crud_and_stock_adjustment(test_db):
    db, _ = test_db
    wh = db.query(Warehouse).first()

    prod = create_product_with_location(
        db,
        ProductCreate(
            sku="TEST-SKU-900",
            name="Test Telemetry Hub",
            category="electronics",
            warehouse_id=wh.id,
            aisle="D",
            rack=4,
            level=2,
            bin=2,
            initial_quantity=100,
        ),
    )
    assert prod.sku == "TEST-SKU-900"

    inv = adjust_stock(
        db,
        prod.id,
        StockAdjustmentRequest(warehouse_id=wh.id, delta=-25, reference="CYCLE-COUNT", notes="Audit removal"),
    )
    assert inv.quantity_on_hand == 75

    mv = db.query(StockMovement).filter(StockMovement.product_id == prod.id).order_by(StockMovement.id.desc()).first()
    assert mv.quantity_delta == -25
    assert mv.quantity_after == 75

    delete_product(db, prod.id)
    assert db.query(Product).filter(Product.id == prod.id).first() is None


def test_csv_export_and_import(test_db):
    db, _ = test_db
    csv_text = export_inventory_csv(db)
    assert "ELEC-101" in csv_text

    import_payload = (
        "sku,name,category,warehouse_code,aisle,rack,level,bin,quantity_on_hand,min_stock_threshold,safety_stock\n"
        "CSV-999,CSV Imported Sensor,electronics,WH-SGP,D,4,3,3,120,30,15\n"
    )
    res = import_inventory_csv(db, import_payload)
    assert res["created"] == 1
    prod = db.query(Product).filter(Product.sku == "CSV-999").first()
    assert prod is not None
