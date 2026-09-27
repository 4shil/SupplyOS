import json
from datetime import date, timedelta

import pytest

from app.config import settings
from app.models import (
    BudgetPeriod,
    FinancialTransaction,
    InventoryRecord,
    Order,
    OrderItem,
    Product,
    Warehouse,
)
from app.schemas import OrderCreate, OrderItemInput, ProductCreate
from app.seed import clear_all_tables, seed_demo_database
from app.services.copilot_service import load_copilot_config, save_copilot_config
from app.services.finance_service import get_financial_overview, set_budget
from app.services.inventory_service import delete_product, list_inventory_enriched
from app.services.order_service import create_order_with_shipment
from app.services.security import get_or_create_admin_passcode
from app.services.workflow_engine import _execute_node


def test_budget_overflow_and_numeric_bounds(client, test_db):
    db, _ = test_db
    # Reject absurd budgets above max cap at validation layer
    bad = client.post("/api/finance/budget", json={"name": "Too Huge", "total_budget": 1e12})
    assert bad.status_code == 422

    # Even if a legacy huge row sits in DB, get_financial_overview must never raise OverflowError
    bp = db.query(BudgetPeriod).filter(BudgetPeriod.is_active == True).first()
    bp.total_budget = 95_000_000.0
    db.commit()
    # Record a tiny 1.0 expense so daily_spend_rate is tiny -> huge raw days
    db.add(
        FinancialTransaction(
            tx_type="operating_expense",
            status="completed",
            amount=1.0,
            category="test",
            reference="TINY",
            description="tiny",
            tx_date=date.today(),
        )
    )
    db.commit()
    ov = client.get("/api/finance/overview")
    assert ov.status_code == 200
    assert ov.json()["predictive"]["days_until_budget_exhaustion"] is not None


def test_product_edit_hydration_fields_present(client):
    items = client.get("/api/inventory").json()
    first = next(i for i in items if i["product_id"] is not None)
    assert "unit_cost" in first and first["unit_cost"] is not None
    assert "selling_price" in first and first["selling_price"] is not None
    assert "min_order_qty" in first and first["min_order_qty"] >= 1


def test_inbound_order_enforces_available_budget(test_db):
    db, _ = test_db
    # Tighten active budget below remaining spend
    set_budget(db, name="Tight Cap", total_budget=1000.0)
    prod = db.query(Product).filter(Product.unit_cost > 100).first()
    wh = db.query(Warehouse).first()

    with pytest.raises(ValueError, match="exceeds active available budget"):
        create_order_with_shipment(
            db,
            OrderCreate(
                direction="inbound",
                warehouse_id=wh.id,
                counterpart_name="Expensive Supplier",
                destination_city="Mumbai",
                expected_date=date.today() + timedelta(days=5),
                items=[OrderItemInput(product_id=prod.id, quantity=50)],
            ),
        )


def test_transfer_node_matches_identical_sku_only(test_db):
    db, _ = test_db
    warehouses = db.query(Warehouse).order_by(Warehouse.id.asc()).all()
    p1 = db.query(Product).order_by(Product.id.asc()).first()
    p2 = db.query(Product).order_by(Product.id.asc()).offset(1).first()

    # Artificially put different products in red vs blue without overlap first
    ctx_diff = {
        "risks": [
            {"product_id": p1.id, "sku": p1.sku, "product_name": p1.name, "warehouse_id": warehouses[0].id, "rack_color": "blue", "current_available": 450, "min_stock_threshold": 30, "recommended_reorder_qty": 0, "is_active": True},
            {"product_id": p2.id, "sku": p2.sku, "product_name": p2.name, "warehouse_id": warehouses[1].id, "rack_color": "red", "current_available": 2, "min_stock_threshold": 30, "recommended_reorder_qty": 40, "is_active": True},
        ]
    }
    _, msg_none, payload_none = _execute_node(db, {"type": "opt_recommend_transfers"}, ctx_diff, execution=None)
    assert payload_none["transfers"] == 0

    # Same SKU stocked across two warehouses -> valid match
    ctx_same = {
        "risks": [
            {"product_id": p1.id, "sku": p1.sku, "product_name": p1.name, "warehouse_id": warehouses[0].id, "rack_color": "blue", "current_available": 450, "min_stock_threshold": 30, "recommended_reorder_qty": 0, "is_active": True},
            {"product_id": p1.id, "sku": p1.sku, "product_name": p1.name, "warehouse_id": warehouses[1].id, "rack_color": "red", "current_available": 2, "min_stock_threshold": 30, "recommended_reorder_qty": 40, "is_active": True},
        ]
    }
    _, _, payload_same = _execute_node(db, {"type": "opt_recommend_transfers"}, ctx_same, execution=None)
    assert payload_same["transfers"] == 1
    assert ctx_same["recommended_transfers"][0]["product_id"] == p1.id


def test_safe_product_archival_and_clean_reset(client, test_db):
    db, _ = test_db
    # Product linked to an OrderItem must be safely archived, not fail FK delete
    oi = db.query(OrderItem).first()
    assert oi is not None
    res = delete_product(db, oi.product_id)
    assert res["archived"] is True and res["deleted"] is False
    prod = db.query(Product).filter(Product.id == oi.product_id).first()
    assert prod is not None and prod.is_archived is True
    # Archived product omitted from operational inventory listing
    assert all(i["product_id"] != oi.product_id for i in list_inventory_enriched(db))
    # Historical OrderItem still intact
    assert db.query(OrderItem).filter(OrderItem.id == oi.id).first() is not None

    # Fresh start & force_reset succeed cleanly with zero FK violations
    r_fresh = client.post("/api/system/fresh-start")
    assert r_fresh.status_code == 200
    assert db.query(Product).count() == 0
    assert db.query(Order).count() == 0

    seed_res = seed_demo_database(db, force_reset=True)
    assert seed_res["seeded"] is True
    assert db.query(BudgetPeriod).count() == 1


def test_encrypted_copilot_key_and_remote_auth_gate(client):
    save_copilot_config("https://api.openai.com/v1/chat/completions", "sk-test-secret-key-1234", "gpt-4o-mini")
    raw_disk = settings.copilot_config_path.read_text(encoding="utf-8")
    assert "sk-test-secret-key-1234" not in raw_disk
    assert "enc:v1:" in raw_disk
    loaded = load_copilot_config()
    assert loaded["api_key"] == "sk-test-secret-key-1234"

    # Simulated proxied remote request (Cloudflare / reverse proxy) requires login
    remote_headers = {"x-forwarded-for": "203.0.113.5"}
    unauth = client.get("/api/inventory", headers=remote_headers)
    assert unauth.status_code == 401

    passcode = get_or_create_admin_passcode()
    login_res = client.post("/api/auth/login", json={"passcode": passcode}, headers=remote_headers)
    assert login_res.status_code == 200
    token = login_res.json()["token"]

    authed = client.get("/api/inventory", headers={**remote_headers, "Authorization": f"Bearer {token}"})
    assert authed.status_code == 200
