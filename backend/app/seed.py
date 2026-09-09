from datetime import date, datetime, timedelta, timezone
import numpy as np
from sqlalchemy.orm import Session

from app.models import (
    AnomalyAlert,
    AnomalyModelRun,
    ApprovalRequest,
    AuditLog,
    AutopilotConfig,
    AutopilotDecision,
    BudgetPeriod,
    DemandHistory,
    FinancialTransaction,
    ForecastModelRun,
    ForecastPoint,
    InventoryRecord,
    InventorySnapshot,
    Order,
    OrderItem,
    Product,
    PurchaseOrderDraft,
    RiskModelRun,
    Shipment,
    StockMovement,
    StockTransferRequest,
    StockoutEvent,
    Supplier,
    SupplierLeadTimeRecord,
    TrainingJob,
    Warehouse,
    Workflow,
    WorkflowExecution,
    WorkflowNodeLog,
)
from app.services.workflow_engine import ensure_prebuilt_workflows


def clear_all_tables(db: Session, *, keep_workflows: bool = False) -> None:
    """Delete all application tables in strict child-to-parent foreign-key order."""
    tables = [
        AuditLog,
        AutopilotDecision,
        AutopilotConfig,
        ApprovalRequest,
        WorkflowNodeLog,
        WorkflowExecution,
    ]
    if not keep_workflows:
        tables.append(Workflow)
    tables.extend([
        AnomalyAlert,
        AnomalyModelRun,
        RiskModelRun,
        StockTransferRequest,
        PurchaseOrderDraft,
        FinancialTransaction,
        BudgetPeriod,
        ForecastPoint,
        ForecastModelRun,
        TrainingJob,
        InventorySnapshot,
        StockoutEvent,
        SupplierLeadTimeRecord,
        Shipment,
        OrderItem,
        Order,
        StockMovement,
        DemandHistory,
        InventoryRecord,
        Product,
        Supplier,
        Warehouse,
    ])
    for tbl in tables:
        db.query(tbl).delete(synchronize_session=False)
    db.commit()


CATALOG_ITEMS = [
    # Electronics (12)
    ("ELEC-101", "Industrial Barcode Scanner Pro", "electronics", "piece", 0.65, 185.0, 5),
    ("ELEC-102", "RFID Warehouse Gate Reader", "electronics", "piece", 3.4, 620.0, 8),
    ("ELEC-103", "Smart Rack Telemetry Sensor", "electronics", "piece", 0.25, 48.0, 4),
    ("ELEC-104", "Rugged Handheld Terminal", "electronics", "piece", 0.55, 410.0, 6),
    ("ELEC-105", "Thermal Shipping Label Printer", "electronics", "piece", 2.8, 240.0, 5),
    ("ELEC-106", "PoE Industrial Network Switch", "electronics", "piece", 1.9, 315.0, 7),
    ("ELEC-107", "Autonomous AGV LiDAR Module", "electronics", "piece", 1.4, 890.0, 12),
    ("ELEC-108", "Cold-Chain Temperature Logger", "electronics", "piece", 0.18, 39.0, 4),
    ("ELEC-109", "Pallet Dimensioning Camera", "electronics", "piece", 2.1, 740.0, 10),
    ("ELEC-110", "Enterprise Wi-Fi 6E Access Point", "electronics", "piece", 1.1, 295.0, 6),
    ("ELEC-111", "UPS Backup Battery Module", "electronics", "carton", 8.5, 360.0, 7),
    ("ELEC-112", "Voice-Pick Bluetooth Headset", "electronics", "piece", 0.3, 145.0, 5),
    # Industrial (12)
    ("IND-201", "Heavy-Duty Steel Pallet Strap", "industrial", "carton", 12.0, 68.0, 5),
    ("IND-202", "Hydraulic Pallet Jack Seal Kit", "industrial", "piece", 1.2, 54.0, 7),
    ("IND-203", "Forklift LED Safety Spotlight", "industrial", "piece", 0.9, 72.0, 5),
    ("IND-204", "Anti-Static ESD Floor Mat Roll", "industrial", "carton", 14.5, 115.0, 8),
    ("IND-205", "Conveyor Roller Bearing Set", "industrial", "carton", 4.2, 88.0, 6),
    ("IND-206", "Pneumatic Dock Bumper Pad", "industrial", "piece", 6.8, 130.0, 9),
    ("IND-207", "High-Torque Electric Screwdriver", "industrial", "piece", 1.7, 165.0, 5),
    ("IND-208", "Safety Lockout Tagout Station", "industrial", "piece", 2.4, 92.0, 4),
    ("IND-209", "Steel Rack Upright Protector", "industrial", "piece", 5.5, 44.0, 6),
    ("IND-210", "Industrial Stretch Wrap Film", "industrial", "carton", 16.0, 58.0, 4),
    ("IND-211", "Dock Leveler Hydraulic Hose", "industrial", "piece", 3.1, 108.0, 8),
    ("IND-212", "Wearable Impact Safety Vest", "industrial", "piece", 0.45, 34.0, 5),
    # Appliances (10)
    ("APP-301", "Commercial Air Curtain Unit", "appliances", "piece", 18.0, 420.0, 10),
    ("APP-302", "Dehumidifier Industrial 50L", "appliances", "piece", 24.0, 510.0, 9),
    ("APP-303", "High-Velocity Warehouse Fan", "appliances", "piece", 11.5, 195.0, 6),
    ("APP-304", "Compact Floor Scrubber Battery", "appliances", "piece", 15.0, 340.0, 8),
    ("APP-305", "Smart Thermostat Hub Zone-4", "appliances", "piece", 0.6, 155.0, 5),
    ("APP-306", "HEPA Air Purifier Commercial", "appliances", "piece", 9.8, 285.0, 7),
    ("APP-307", "UV-C Dock Sanitizer Lamp", "appliances", "piece", 3.2, 210.0, 6),
    ("APP-308", "Portable Evaporative Cooler", "appliances", "piece", 19.5, 390.0, 9),
    ("APP-309", "Electric Pallet Scale Display", "appliances", "piece", 2.6, 260.0, 7),
    ("APP-310", "Automated Tape Dispenser", "appliances", "piece", 6.4, 310.0, 6),
    # Consumer / Packaging (10)
    ("CON-401", "Corrugated Shipping Box 40x30", "consumer", "carton", 9.0, 28.0, 3),
    ("CON-402", "Biodegradable Void Fill Peanuts", "consumer", "carton", 4.5, 32.0, 4),
    ("CON-403", "Tamper-Evident Security Tape", "consumer", "carton", 5.2, 41.0, 4),
    ("CON-404", "Thermal Direct 4x6 Labels (5k)", "consumer", "carton", 6.0, 36.0, 3),
    ("CON-405", "Padded Kraft Mailer Pack (100)", "consumer", "carton", 7.4, 46.0, 4),
    ("CON-406", "Waterproof Document Pouch Pack", "consumer", "carton", 2.2, 24.0, 3),
    ("CON-407", "Heavy Duty Corner Protectors", "consumer", "carton", 8.1, 38.0, 5),
    ("CON-408", "Reusable Collapsible Crate 60L", "consumer", "piece", 3.1, 29.0, 5),
    ("CON-409", "Desiccant Silica Gel Case (500)", "consumer", "carton", 6.5, 35.0, 4),
    ("CON-410", "Recycled Kraft Wrapping Roll", "consumer", "carton", 11.0, 31.0, 4),
    # Cold Chain (6)
    ("CLD-501", "Insulated EPS Pharma Shipper", "cold_chain", "carton", 5.8, 76.0, 6),
    ("CLD-502", "Phase-Change Gel Pack -20C", "cold_chain", "carton", 10.2, 49.0, 5),
    ("CLD-503", "Cryo Thermal Pallet Blanket", "cold_chain", "piece", 7.5, 165.0, 8),
    ("CLD-504", "Refrigerated Strip Curtain Kit", "cold_chain", "piece", 12.4, 140.0, 7),
    ("CLD-505", "Dry Ice Insulated Tote 45L", "cold_chain", "piece", 8.9, 220.0, 9),
    ("CLD-506", "Glycol Buffer Probe Vial", "cold_chain", "piece", 0.35, 32.0, 5),
]


def seed_demo_database(db: Session, force_reset: bool = False) -> dict:
    """
    Seed a deterministic, realistic demonstration dataset:
      - 3 warehouses
      - 6 suppliers
      - 50 products across 5 categories
      - Rack slots (including healthy, approaching shortage, stockout, excess, and inactive/grey racks)
      - 365 days of seasonal daily demand per product
      - Stock movements, inbound/outbound orders, and shipments
    """
    if force_reset:
        clear_all_tables(db, keep_workflows=False)

    if db.query(Warehouse).count() > 0:
        return {"seeded": False, "message": "Database already populated."}

    rng = np.random.default_rng(42)
    today = date.today()
    now = datetime.now(timezone.utc)

    warehouses = [
        Warehouse(
            code="WH-SGP",
            name="Singapore Hub",
            city="Singapore",
            country="Singapore",
            address="18 Jurong Logistics Hub, Singapore 629121",
            capacity_units=12000,
            storage_cost_per_unit=0.65,
            latitude=1.3187,
            longitude=103.7042,
            dock_count=6,
        ),
        Warehouse(
            code="WH-MUM",
            name="Mumbai West Distribution Centre",
            city="Mumbai",
            country="India",
            address="Plot 42, Bhiwandi Logistics Park, Maharashtra 421302",
            capacity_units=14000,
            storage_cost_per_unit=0.42,
            latitude=19.2813,
            longitude=73.0483,
            dock_count=6,
        ),
        Warehouse(
            code="WH-SHA",
            name="Shah Alam Regional Hub",
            city="Shah Alam",
            country="Malaysia",
            address="Persiaran Jubli Perak, Seksyen 22, 40300 Shah Alam",
            capacity_units=11000,
            storage_cost_per_unit=0.48,
            latitude=3.0733,
            longitude=101.5185,
            dock_count=6,
        ),
    ]
    db.add_all(warehouses)
    db.flush()

    suppliers = [
        Supplier(code="SUP-APAC", name="Apex Precision Controls", contact_email="orders@apexprecision.example", phone="+65-6412-8801", country="Singapore", lead_time_days=5, reliability_score=96.4),
        Supplier(code="SUP-MUM", name="Deccan Industrial Packaging", contact_email="dispatch@deccanpack.example", phone="+91-22-4910-2200", country="India", lead_time_days=4, reliability_score=94.2),
        Supplier(code="SUP-MY", name="Klang Valley Robotics & Hardware", contact_email="supply@klangrobotics.example", phone="+60-3-5519-4400", country="Malaysia", lead_time_days=6, reliability_score=95.0),
        Supplier(code="SUP-TYO", name="Kansai Sensor Systems", contact_email="export@kansaisensor.example", phone="+81-6-6201-9930", country="Japan", lead_time_days=10, reliability_score=98.1),
        Supplier(code="SUP-DEU", name="Rhein Thermal Engineering", contact_email="logistics@rheinthermal.example", phone="+49-211-8840-120", country="Germany", lead_time_days=12, reliability_score=97.3),
        Supplier(code="SUP-SHZ", name="Pearl River Electronics", contact_email="trade@pearlriverelec.example", phone="+86-755-8290-3310", country="China", lead_time_days=8, reliability_score=91.8),
    ]
    db.add_all(suppliers)
    db.flush()

    # Create 50 products & assign to 3 warehouses across Aisles A-D, Racks 1-4, Levels 1-3
    products: list[Product] = []
    inv_records: list[InventoryRecord] = []
    demand_rows: list[DemandHistory] = []
    movement_rows: list[StockMovement] = []

    aisles = ["A", "B", "C", "D"]
    slot_counters = {w.id: 0 for w in warehouses}
    snapshot_rows: list[InventorySnapshot] = []
    stockout_rows: list[StockoutEvent] = []
    lead_time_rows: list[SupplierLeadTimeRecord] = []

    for idx, (sku, name, cat, unit, weight, cost, lead_hint) in enumerate(CATALOG_ITEMS):
        sup = suppliers[idx % len(suppliers)]
        base_daily = float(rng.integers(5, 22))
        trend_type = idx % 5  # Mix increasing, stable, decreasing, seasonal
        min_thresh = int(round(base_daily * (sup.lead_time_days + 4)))
        safety = int(round(base_daily * 3.5))

        prod = Product(
            sku=sku,
            name=name,
            category=cat,
            unit=unit,
            unit_weight_kg=weight,
            unit_cost=cost,
            selling_price=round(cost * float(rng.uniform(1.38, 1.65)), 2),
            min_order_qty=int(rng.choice([10, 15, 20, 25])),
            min_stock_threshold=min_thresh,
            safety_stock=safety,
            supplier_id=sup.id,
            is_demo=True,
        )
        db.add(prod)
        db.flush()
        products.append(prod)

        wh = warehouses[idx % len(warehouses)]
        slot_idx = slot_counters[wh.id]
        slot_counters[wh.id] += 1

        aisle = aisles[(slot_idx // 9) % 4]
        rack = ((slot_idx // 3) % 3) + 1  # Racks 1-3 populated; Rack 4 reserved for demo empty/grey + user additions
        level = (slot_idx % 3) + 1
        bin_num = 1

        # Deliberately engineer stockout, approaching shortage, healthy, and excess scenarios
        if idx in (0, 6, 13, 24, 35, 44):
            # Critical stockout / ultra-low stock (< 3 days)
            qty = int(max(4, round(base_daily * 1.8)))
            reserved = min(qty, int(rng.integers(0, 4)))
        elif idx in (2, 8, 15, 21, 29, 38, 46):
            # Approaching shortage (5 - 10 days)
            qty = int(round(base_daily * 7.5))
            reserved = int(rng.integers(2, 8))
        elif idx in (4, 11, 18, 27, 33, 41, 48):
            # Excess inventory (> 85% rack capacity)
            qty = int(rng.integers(435, 485))
            reserved = int(rng.integers(0, 10))
        else:
            # Healthy stock (20 - 40 days coverage)
            qty = int(round(base_daily * float(rng.uniform(22, 38))))
            qty = min(380, max(min_thresh + 40, qty))
            reserved = int(rng.integers(0, 12))

        rec = InventoryRecord(
            warehouse_id=wh.id,
            product_id=prod.id,
            aisle=aisle,
            rack=rack,
            level=level,
            bin=bin_num,
            quantity_on_hand=qty,
            quantity_reserved=min(qty, reserved),
            max_capacity=500,
            is_active=True,
        )
        inv_records.append(rec)

        # Generate 365 days of realistic seasonal demand history
        phase = float(rng.uniform(0, 2 * np.pi))
        for d_offset in range(365, 0, -1):
            d = today - timedelta(days=d_offset)
            day_idx = 365 - d_offset
            # Yearly seasonality (Q4 surge + mid-year modulation)
            yearly = 1.0 + 0.25 * np.sin(2 * np.pi * (day_idx / 365.0) + phase)
            # Weekly seasonality (Mon-Fri busier, Sat-Sun quieter)
            dow = d.weekday()
            weekly = 1.15 if dow < 5 else 0.65
            # Trend component
            if trend_type in (0, 1):
                trend = 1.0 + 0.35 * (day_idx / 365.0)  # increasing
            elif trend_type == 2:
                trend = 1.0 - 0.18 * (day_idx / 365.0)  # mild decrease
            else:
                trend = 1.0 + 0.04 * (day_idx / 365.0)  # stable

            mean_q = max(1.0, base_daily * yearly * weekly * trend)
            q_val = int(max(0, rng.poisson(mean_q)))
            demand_rows.append(
                DemandHistory(
                    warehouse_id=wh.id,
                    product_id=prod.id,
                    date=d,
                    quantity=q_val,
                    source="demo",
                )
            )

        # Simulate realistic 180-day historical inventory & supplier lead-time trajectory
        # Explicitly tagged source="simulated_backfill" (distinct from observed operational writes)
        prod_demands = demand_rows[-180:]
        sim_stock = int(round(base_daily * float(rng.uniform(12, 26))))
        pending_arrivals: list[tuple[int, int]] = []  # (arrival_step_idx, order_qty)
        for step_idx, d_row in enumerate(prod_demands):
            arrived_today = sum(q for arr_s, q in pending_arrivals if arr_s == step_idx)
            if arrived_today > 0:
                sim_stock += arrived_today
            pending_arrivals = [(arr_s, q) for arr_s, q in pending_arrivals if arr_s > step_idx]

            in_transit_qty = sum(q for _, q in pending_arrivals)
            fulfilled = min(sim_stock, d_row.quantity)
            unmet = max(0, d_row.quantity - sim_stock)
            sim_stock = max(0, sim_stock - fulfilled)
            stockout_flag = sim_stock == 0 or unmet > 0

            snapshot_rows.append(
                InventorySnapshot(
                    warehouse_id=wh.id,
                    product_id=prod.id,
                    snapshot_date=d_row.date,
                    quantity_on_hand=sim_stock,
                    quantity_reserved=0,
                    incoming_qty=in_transit_qty,
                    daily_demand=d_row.quantity,
                    stockout_occurred=stockout_flag,
                    source="simulated_backfill",
                )
            )
            if unmet > 0:
                stockout_rows.append(
                    StockoutEvent(
                        warehouse_id=wh.id,
                        product_id=prod.id,
                        event_date=d_row.date,
                        unmet_units=unmet,
                        source="simulated_backfill",
                    )
                )

            # Place periodic stochastic replenishment order when net inventory falls below reorder point
            if (sim_stock + in_transit_qty) <= min_thresh and not pending_arrivals:
                delay_delta = int(rng.integers(-1, 4))
                actual_lt = max(2, sup.lead_time_days + delay_delta)
                order_qty = max(prod.min_order_qty, int(round(base_daily * (sup.lead_time_days + 12))))
                pending_arrivals.append((step_idx + actual_lt, order_qty))
                lead_time_rows.append(
                    SupplierLeadTimeRecord(
                        supplier_id=sup.id,
                        product_id=prod.id,
                        expected_days=sup.lead_time_days,
                        actual_days=actual_lt,
                        source="simulated_backfill",
                    )
                )

    # Add intentional empty/inactive rack slots (Rack 4 in each warehouse) so Grey racks appear in 3D view
    for wh in warehouses:
        for aisle in ("A", "B"):
            inv_records.append(
                InventoryRecord(
                    warehouse_id=wh.id,
                    product_id=None,
                    aisle=aisle,
                    rack=4,
                    level=1,
                    bin=1,
                    quantity_on_hand=0,
                    quantity_reserved=0,
                    max_capacity=500,
                    is_active=False,
                )
            )

    db.add_all(inv_records)
    db.flush()
    db.bulk_save_objects(demand_rows)
    db.bulk_save_objects(snapshot_rows)
    db.bulk_save_objects(stockout_rows)
    db.bulk_save_objects(lead_time_rows)

    # Seed default Autopilot configuration
    db.add(
        AutopilotConfig(
            enabled=True,
            objective="balanced",
            max_cycle_budget=75000.0,
            interval_minutes=15,
            auto_stage_po=True,
            auto_stage_transfers=True,
            require_approval=True,
        )
    )

    # Seed realistic recent StockMovements
    for idx, prod in enumerate(products[:24]):
        rec = next(r for r in inv_records if r.product_id == prod.id)
        m_type = "inbound" if idx % 2 == 0 else "outbound"
        delta = int(rng.integers(15, 60)) if m_type == "inbound" else -int(rng.integers(8, 30))
        movement_rows.append(
            StockMovement(
                warehouse_id=rec.warehouse_id,
                product_id=prod.id,
                inventory_record_id=rec.id,
                movement_type=m_type,
                quantity_delta=delta,
                quantity_after=max(0, rec.quantity_on_hand),
                reference=f"DEMO-{1000 + idx}",
                notes="Demo operational stock movement",
                is_demo=True,
                created_at=now - timedelta(hours=int(rng.integers(2, 120))),
            )
        )
    db.bulk_save_objects(movement_rows)

    # Seed 12 realistic inbound & outbound orders + shipments across the 3 warehouses
    demo_orders = [
        ("inbound", warehouses[0], suppliers[0], "Apex Precision Controls", "Singapore", "Singapore", "in_transit", "urgent", 2, "loading", 1, "TRK-SGP-01", [products[0], products[3]]),
        ("outbound", warehouses[0], None, "Jurong MedTech Assembly", "Singapore", "Singapore", "confirmed", "normal", 1, "loading", 2, "TRK-SGP-02", [products[9], products[12]]),
        ("inbound", warehouses[0], suppliers[3], "Kansai Sensor Systems", "Osaka", "Japan", "confirmed", "normal", 5, "scheduled", 3, "TRK-SGP-03", [products[6]]),
        ("outbound", warehouses[0], None, "Changi Cold Logistics", "Singapore", "Singapore", "delivered", "normal", -2, "delivered", 4, "TRK-SGP-04", [products[45]]),
        ("inbound", warehouses[1], suppliers[1], "Deccan Industrial Packaging", "Pune", "India", "in_transit", "urgent", 1, "in_transit", 1, "TRK-MUM-01", [products[13], products[40]]),
        ("outbound", warehouses[1], None, "Western Freight Terminal", "Mumbai", "India", "confirmed", "normal", 2, "loading", 2, "TRK-MUM-02", [products[1], products[16]]),
        ("outbound", warehouses[1], None, "Ahmedabad Pharma Hub", "Ahmedabad", "India", "in_transit", "urgent", 1, "in_transit", 3, "TRK-MUM-03", [products[46]]),
        ("inbound", warehouses[1], suppliers[4], "Rhein Thermal Engineering", "Dusseldorf", "Germany", "pending", "normal", 7, "scheduled", 4, "TRK-MUM-04", [products[25]]),
        ("inbound", warehouses[2], suppliers[2], "Klang Valley Robotics", "Klang", "Malaysia", "in_transit", "urgent", 2, "in_transit", 1, "TRK-SHA-01", [products[2], products[24]]),
        ("outbound", warehouses[2], None, "Penang Semiconductor Fab", "Penang", "Malaysia", "confirmed", "normal", 1, "loading", 2, "TRK-SHA-02", [products[5], products[17]]),
        ("outbound", warehouses[2], None, "Johor Port Distribution", "Johor Bahru", "Malaysia", "delivered", "normal", -1, "delivered", 3, "TRK-SHA-03", [products[14]]),
        ("inbound", warehouses[2], suppliers[5], "Pearl River Electronics", "Shenzhen", "China", "confirmed", "normal", 4, "scheduled", 4, "TRK-SHA-04", [products[35]]),
    ]

    for i, (direction, wh, sup, counterpart, city, country, o_status, prio, day_off, s_status, dock_no, truck, prods) in enumerate(demo_orders, start=1):
        ord_obj = Order(
            order_number=f"ORD-2026-{100 + i}",
            direction=direction,
            warehouse_id=wh.id,
            supplier_id=sup.id if sup else None,
            counterpart_name=counterpart,
            destination_city=city,
            destination_country=country,
            status=o_status,
            priority=prio,
            expected_date=today + timedelta(days=day_off),
            completed_at=(now - timedelta(days=abs(day_off))) if o_status == "delivered" else None,
            notes="Demonstration order record",
            is_demo=True,
        )
        db.add(ord_obj)
        db.flush()

        tot_q = 0
        tot_w = 0.0
        for p in prods:
            q = 35 if direction == "inbound" else 18
            db.add(OrderItem(order_id=ord_obj.id, product_id=p.id, quantity=q, unit_weight_kg=p.unit_weight_kg))
            tot_q += q
            tot_w += q * p.unit_weight_kg

        db.add(
            Shipment(
                order_id=ord_obj.id,
                shipment_number=f"SHP-2026-{200 + i}",
                carrier="SupplyOS Freight",
                dock_number=dock_no,
                truck_code=truck,
                total_cargo_qty=tot_q,
                total_weight_kg=round(tot_w, 2),
                status=s_status,
                destination=f"{city}, {country}",
                eta_date=today + timedelta(days=day_off),
                dispatched_at=now - timedelta(hours=6) if s_status in ("in_transit", "delivered") else None,
                delivered_at=now - timedelta(days=1) if s_status == "delivered" else None,
            )
        )

    # Seed SupplyFinance active monthly budget & realistic financial ledger
    month_start = today.replace(day=1)
    month_end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    db.add(
        BudgetPeriod(
            name=f"{today.strftime('%B %Y')} Purchasing Budget",
            period_type="monthly",
            start_date=month_start,
            end_date=month_end,
            total_budget=260000.0,
            currency="INR",
            is_active=True,
        )
    )

    fin_txs = []
    # Completed inbound purchase expenses + sales revenue + 2 deliberate anomalies (price & movement spikes)
    for idx, prod in enumerate(products[:16]):
        tx_d = today - timedelta(days=int(rng.integers(1, 20)))
        if tx_d < month_start:
            tx_d = month_start
        if idx % 2 == 0:
            qty = int(rng.integers(25, 55))
            # Inject an unusually high supplier price batch on idx == 4 for Isolation Forest detection
            mult = 1.95 if idx == 4 else 1.0
            fin_txs.append(
                FinancialTransaction(
                    tx_type="purchase_expense",
                    status="completed",
                    amount=round(qty * prod.unit_cost * mult, 2),
                    currency="INR",
                    category="inventory_purchase",
                    warehouse_id=warehouses[idx % len(warehouses)].id,
                    product_id=prod.id,
                    reference=f"PO-HIST-{300 + idx}",
                    description=f"Restock batch for {prod.sku} ({qty} units)",
                    tx_date=tx_d,
                    is_demo=True,
                )
            )
        else:
            qty = int(rng.integers(20, 45))
            fin_txs.append(
                FinancialTransaction(
                    tx_type="sales_revenue",
                    status="completed",
                    amount=round(qty * prod.selling_price, 2),
                    currency="INR",
                    category="product_sales",
                    warehouse_id=warehouses[idx % len(warehouses)].id,
                    product_id=prod.id,
                    reference=f"INV-SALE-{400 + idx}",
                    description=f"Customer sales batch for {prod.sku} ({qty} units)",
                    tx_date=tx_d,
                    is_demo=True,
                )
            )
    # Add committed POs for open inbound demo orders
    fin_txs.append(
        FinancialTransaction(
            tx_type="committed_po",
            status="committed",
            amount=36500.0,
            currency="INR",
            category="inventory_purchase",
            warehouse_id=warehouses[0].id,
            reference="ORD-2026-101",
            description="Committed inbound replenishment orders in transit",
            tx_date=today,
            is_demo=True,
        )
    )
    # Inject one abnormal stock movement spike on product[9] for Isolation Forest detection
    rec_spike = next(r for r in inv_records if r.product_id == products[9].id)
    db.add(
        StockMovement(
            warehouse_id=rec_spike.warehouse_id,
            product_id=products[9].id,
            inventory_record_id=rec_spike.id,
            movement_type="adjustment_remove",
            quantity_delta=-145,
            quantity_after=max(0, rec_spike.quantity_on_hand),
            reference="AUDIT-SPIKE-01",
            notes="Large unscheduled bulk write-off requiring review",
            is_demo=True,
            created_at=now - timedelta(hours=14),
        )
    )
    db.add_all(fin_txs)
    db.add(
        AuditLog(
            actor="system",
            action="demo_initialized",
            entity_type="system",
            summary="Initialized SupplyOS 2.0 demo dataset (3 warehouses, 50 SKUs, SupplyFinance ledger, 6 SupplyFlow templates)",
        )
    )

    db.commit()
    ensure_prebuilt_workflows(db)
    return {
        "seeded": True,
        "warehouses": len(warehouses),
        "suppliers": len(suppliers),
        "products": len(products),
        "demand_records": len(demand_rows),
        "orders": len(demo_orders),
    }
