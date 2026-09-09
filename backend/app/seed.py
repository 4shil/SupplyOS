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
