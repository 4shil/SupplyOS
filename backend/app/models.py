from datetime import date, datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Warehouse(Base):
    __tablename__ = "warehouses"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(24), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    city = Column(String(80), nullable=False)
    country = Column(String(80), nullable=False)
    address = Column(String(240), nullable=False, default="")
    capacity_units = Column(Integer, nullable=False, default=10000)
    storage_cost_per_unit = Column(Float, nullable=False, default=0.5)
    latitude = Column(Float, nullable=False, default=0.0)
    longitude = Column(Float, nullable=False, default=0.0)
    dock_count = Column(Integer, nullable=False, default=6)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    inventory_records = relationship("InventoryRecord", back_populates="warehouse", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="warehouse")


class Supplier(Base):
    __tablename__ = "suppliers"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(24), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    contact_email = Column(String(120), nullable=False, default="")
    phone = Column(String(40), nullable=False, default="")
    country = Column(String(80), nullable=False, default="")
    lead_time_days = Column(Integer, nullable=False, default=7)
    reliability_score = Column(Float, nullable=False, default=95.0)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    products = relationship("Product", back_populates="supplier")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String(40), unique=True, nullable=False, index=True)
    name = Column(String(160), nullable=False)
    category = Column(String(40), nullable=False, index=True)
    unit = Column(String(24), nullable=False, default="piece")
    unit_weight_kg = Column(Float, nullable=False, default=1.5)
    unit_cost = Column(Numeric(14, 2, asdecimal=False), nullable=False, default=25.0)
    selling_price = Column(Numeric(14, 2, asdecimal=False), nullable=False, default=40.0)
    min_order_qty = Column(Integer, nullable=False, default=10)
    min_stock_threshold = Column(Integer, nullable=False, default=40)
    safety_stock = Column(Integer, nullable=False, default=25)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=True)
    is_demo = Column(Boolean, nullable=False, default=False)
    is_archived = Column(Boolean, nullable=False, default=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    supplier = relationship("Supplier", back_populates="products")
    inventory_records = relationship("InventoryRecord", back_populates="product", cascade="all, delete-orphan")
    demand_history = relationship("DemandHistory", back_populates="product", cascade="all, delete-orphan")
    forecast_runs = relationship("ForecastModelRun", back_populates="product", cascade="all, delete-orphan")


class InventoryRecord(Base):
    __tablename__ = "inventory_records"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "aisle", "rack", "level", "bin", name="uq_warehouse_slot"),
    )

    id = Column(Integer, primary_key=True, index=True)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=True, index=True)
    aisle = Column(String(8), nullable=False)
    rack = Column(Integer, nullable=False)
    level = Column(Integer, nullable=False, default=1)
    bin = Column(Integer, nullable=False, default=1)
    quantity_on_hand = Column(Integer, nullable=False, default=0)
    quantity_reserved = Column(Integer, nullable=False, default=0)
    max_capacity = Column(Integer, nullable=False, default=500)
    is_active = Column(Boolean, nullable=False, default=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    warehouse = relationship("Warehouse", back_populates="inventory_records")
    product = relationship("Product", back_populates="inventory_records")


class StockMovement(Base):
    __tablename__ = "stock_movements"

    id = Column(Integer, primary_key=True, index=True)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    inventory_record_id = Column(Integer, ForeignKey("inventory_records.id", ondelete="SET NULL"), nullable=True)
    movement_type = Column(String(32), nullable=False, index=True)
    quantity_delta = Column(Integer, nullable=False)
    quantity_after = Column(Integer, nullable=False)
    reference = Column(String(80), nullable=False, default="MANUAL")
    notes = Column(Text, nullable=False, default="")
    is_demo = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    warehouse = relationship("Warehouse")
    product = relationship("Product")


class DemandHistory(Base):
    __tablename__ = "demand_history"
    __table_args__ = (
        Index("idx_demand_product_date", "product_id", "date"),
    )

    id = Column(Integer, primary_key=True, index=True)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    date = Column(Date, nullable=False, index=True)
    quantity = Column(Integer, nullable=False)
    source = Column(String(32), nullable=False, default="demo")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    product = relationship("Product", back_populates="demand_history")
    warehouse = relationship("Warehouse")


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String(40), unique=True, nullable=False, index=True)
    direction = Column(String(16), nullable=False, index=True)  # inbound | outbound
    warehouse_id = Column(Integer, ForeignKey("warehouses.id"), nullable=False, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=True)
    counterpart_name = Column(String(160), nullable=False)
    destination_city = Column(String(80), nullable=False)
    destination_country = Column(String(80), nullable=False, default="")
    status = Column(String(24), nullable=False, default="pending", index=True)  # pending|confirmed|in_transit|delivered|cancelled
    priority = Column(String(16), nullable=False, default="normal")
    expected_date = Column(Date, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    notes = Column(Text, nullable=False, default="")
    is_demo = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    warehouse = relationship("Warehouse", back_populates="orders")
    supplier = relationship("Supplier")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    shipment = relationship("Shipment", back_populates="order", uselist=False, cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_weight_kg = Column(Float, nullable=False, default=1.0)

    order = relationship("Order", back_populates="items")
    product = relationship("Product")


class Shipment(Base):
    __tablename__ = "shipments"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), unique=True, nullable=False)
    shipment_number = Column(String(40), unique=True, nullable=False, index=True)
    carrier = Column(String(80), nullable=False, default="SupplyOS Freight")
    dock_number = Column(Integer, nullable=False, default=1)
    truck_code = Column(String(32), nullable=False, default="TRK-101")
    total_cargo_qty = Column(Integer, nullable=False, default=0)
    total_weight_kg = Column(Float, nullable=False, default=0.0)
    status = Column(String(24), nullable=False, default="scheduled")  # scheduled|loading|in_transit|delivered|delayed
    destination = Column(String(120), nullable=False)
    eta_date = Column(Date, nullable=False)
    dispatched_at = Column(DateTime(timezone=True), nullable=True)
    delivered_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    order = relationship("Order", back_populates="shipment")


class ForecastModelRun(Base):
    __tablename__ = "forecast_model_runs"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    model_type = Column(String(32), nullable=False, default="prophet")
    status = Column(String(24), nullable=False, default="trained")  # trained|insufficient_data|failed
    train_rows = Column(Integer, nullable=False, default=0)
    test_rows = Column(Integer, nullable=False, default=0)
    train_start_date = Column(Date, nullable=True)
    train_end_date = Column(Date, nullable=True)
    test_start_date = Column(Date, nullable=True)
    test_end_date = Column(Date, nullable=True)
    mae = Column(Float, nullable=True)
    rmse = Column(Float, nullable=True)
    wape = Column(Float, nullable=True)
    baseline_mae = Column(Float, nullable=True)
    baseline_rmse = Column(Float, nullable=True)
    baseline_wape = Column(Float, nullable=True)
    trend_direction = Column(String(24), nullable=False, default="stable")
    trend_slope = Column(Float, nullable=False, default=0.0)
    artifact_path = Column(String(260), nullable=True)
    warning_message = Column(Text, nullable=True)
    trained_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    product = relationship("Product", back_populates="forecast_runs")
    points = relationship("ForecastPoint", back_populates="run", cascade="all, delete-orphan")


class ForecastPoint(Base):
    __tablename__ = "forecast_points"
    __table_args__ = (
        Index("idx_forecast_point_run_kind", "run_id", "kind"),
    )

    id = Column(Integer, primary_key=True, index=True)
    run_id = Column(Integer, ForeignKey("forecast_model_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    date = Column(Date, nullable=False)
    kind = Column(String(16), nullable=False)  # test_eval | forecast
    actual = Column(Float, nullable=True)
    yhat = Column(Float, nullable=False)
    yhat_lower = Column(Float, nullable=False)
    yhat_upper = Column(Float, nullable=False)
    baseline_yhat = Column(Float, nullable=True)

    run = relationship("ForecastModelRun", back_populates="points")


class TrainingJob(Base):
    __tablename__ = "training_jobs"

    id = Column(String(40), primary_key=True)
    status = Column(String(24), nullable=False, default="queued")
    total_products = Column(Integer, nullable=False, default=0)
    completed_products = Column(Integer, nullable=False, default=0)
    failed_products = Column(Integer, nullable=False, default=0)
    message = Column(Text, nullable=False, default="")
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------------------
# SupplyOS 2.0 — SupplyFinance, SupplyBrain (Risk/Anomaly/Opt), SupplyFlow
# ---------------------------------------------------------------------------

class BudgetPeriod(Base):
    __tablename__ = "budget_periods"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(80), nullable=False)
    period_type = Column(String(24), nullable=False, default="monthly")  # monthly | custom
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    total_budget = Column(Numeric(14, 2, asdecimal=False), nullable=False, default=250000.0)
    currency = Column(String(8), nullable=False, default="INR")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class FinancialTransaction(Base):
    __tablename__ = "financial_transactions"

    id = Column(Integer, primary_key=True, index=True)
    tx_type = Column(String(32), nullable=False, index=True)  # purchase_expense | sales_revenue | operating_expense | committed_po
    status = Column(String(24), nullable=False, default="completed", index=True)  # completed | committed | cancelled
    amount = Column(Numeric(14, 2, asdecimal=False), nullable=False)
    currency = Column(String(8), nullable=False, default="INR")
    category = Column(String(48), nullable=False, default="inventory_purchase")
    warehouse_id = Column(Integer, ForeignKey("warehouses.id", ondelete="SET NULL"), nullable=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True)
    reference = Column(String(80), nullable=False, default="MANUAL")
    description = Column(Text, nullable=False, default="")
    tx_date = Column(Date, nullable=False, index=True)
    is_demo = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PurchaseOrderDraft(Base):
    __tablename__ = "purchase_order_drafts"

    id = Column(Integer, primary_key=True, index=True)
    draft_number = Column(String(40), unique=True, nullable=False, index=True)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    supplier_id = Column(Integer, ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True)
    quantity = Column(Integer, nullable=False)
    unit_cost = Column(Numeric(14, 2, asdecimal=False), nullable=False)
    total_cost = Column(Numeric(14, 2, asdecimal=False), nullable=False)
    status = Column(String(24), nullable=False, default="pending_approval", index=True)  # pending_approval | approved | rejected | executed
    source = Column(String(32), nullable=False, default="optimizer")  # optimizer | workflow | manual | copilot
    workflow_execution_id = Column(Integer, nullable=True)
    reason = Column(Text, nullable=False, default="")
    approved_order_id = Column(Integer, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    decided_at = Column(DateTime(timezone=True), nullable=True)

    warehouse = relationship("Warehouse")
    product = relationship("Product")
    supplier = relationship("Supplier")


class StockTransferRequest(Base):
    __tablename__ = "stock_transfer_requests"

    id = Column(Integer, primary_key=True, index=True)
    transfer_number = Column(String(40), unique=True, nullable=False, index=True)
    from_warehouse_id = Column(Integer, ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False)
    to_warehouse_id = Column(Integer, ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    quantity = Column(Integer, nullable=False)
    status = Column(String(24), nullable=False, default="pending_approval", index=True)  # pending_approval | completed | rejected
    reason = Column(Text, nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class RiskModelRun(Base):
    __tablename__ = "risk_model_runs"

    id = Column(Integer, primary_key=True, index=True)
    model_type = Column(String(32), nullable=False, default="lightgbm")
    status = Column(String(24), nullable=False, default="trained")  # trained | insufficient_data
    train_rows = Column(Integer, nullable=False, default=0)
    test_rows = Column(Integer, nullable=False, default=0)
    precision = Column(Float, nullable=True)
    recall = Column(Float, nullable=True)
    f1 = Column(Float, nullable=True)
    pr_auc = Column(Float, nullable=True)
    feature_importances_json = Column(Text, nullable=False, default="{}")
    artifact_path = Column(String(260), nullable=True)
    warning_message = Column(Text, nullable=True)
    trained_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AnomalyModelRun(Base):
    __tablename__ = "anomaly_model_runs"

    id = Column(Integer, primary_key=True, index=True)
    model_type = Column(String(32), nullable=False, default="isolation_forest")
    status = Column(String(24), nullable=False, default="trained")
    samples_evaluated = Column(Integer, nullable=False, default=0)
    anomalies_flagged = Column(Integer, nullable=False, default=0)
    precision = Column(Float, nullable=True)
    recall = Column(Float, nullable=True)
    f1 = Column(Float, nullable=True)
    artifact_path = Column(String(260), nullable=True)
    trained_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AnomalyAlert(Base):
    __tablename__ = "anomaly_alerts"

    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(40), nullable=False, index=True)  # movement_spike | demand_spike | price_anomaly | expense_anomaly | discrepancy
    severity = Column(String(16), nullable=False, default="medium")  # high | medium | low
    warehouse_id = Column(Integer, ForeignKey("warehouses.id", ondelete="SET NULL"), nullable=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    anomaly_score = Column(Float, nullable=False, default=0.0)
    title = Column(String(180), nullable=False)
    explanation = Column(Text, nullable=False)
    status = Column(String(24), nullable=False, default="open", index=True)  # open | reviewed | dismissed
    is_simulated = Column(Boolean, nullable=False, default=False)
    detected_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class Workflow(Base):
    __tablename__ = "workflows"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=False, default="")
    template_key = Column(String(64), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    schedule_cron = Column(String(64), nullable=True)
    trigger_type = Column(String(32), nullable=False, default="manual")
    nodes_json = Column(Text, nullable=False, default="[]")
    edges_json = Column(Text, nullable=False, default="[]")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    executions = relationship("WorkflowExecution", back_populates="workflow", cascade="all, delete-orphan")


class WorkflowExecution(Base):
    __tablename__ = "workflow_executions"

    id = Column(Integer, primary_key=True, index=True)
    workflow_id = Column(Integer, ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    trigger_source = Column(String(40), nullable=False, default="manual")
    idempotency_key = Column(String(80), nullable=True, index=True)
    status = Column(String(24), nullable=False, default="running", index=True)  # running | waiting_approval | completed | failed | cancelled
    summary = Column(Text, nullable=False, default="")
    context_json = Column(Text, nullable=False, default="{}")
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    workflow = relationship("Workflow", back_populates="executions")
    node_logs = relationship("WorkflowNodeLog", back_populates="execution", cascade="all, delete-orphan")


class WorkflowNodeLog(Base):
    __tablename__ = "workflow_node_logs"

    id = Column(Integer, primary_key=True, index=True)
    execution_id = Column(Integer, ForeignKey("workflow_executions.id", ondelete="CASCADE"), nullable=False, index=True)
    node_id = Column(String(64), nullable=False)
    node_label = Column(String(120), nullable=False)
    node_category = Column(String(32), nullable=False)
    status = Column(String(24), nullable=False)  # completed | skipped | waiting_approval | failed
    output_summary = Column(Text, nullable=False, default="")
    output_json = Column(Text, nullable=False, default="{}")
    duration_ms = Column(Integer, nullable=False, default=0)
    executed_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    execution = relationship("WorkflowExecution", back_populates="node_logs")


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id = Column(Integer, primary_key=True, index=True)
    approval_type = Column(String(32), nullable=False)  # purchase_order | stock_transfer | budget_adjustment
    title = Column(String(180), nullable=False)
    description = Column(Text, nullable=False)
    status = Column(String(24), nullable=False, default="pending", index=True)  # pending | approved | rejected
    workflow_execution_id = Column(Integer, ForeignKey("workflow_executions.id", ondelete="SET NULL"), nullable=True)
    reference_id = Column(Integer, nullable=True)
    estimated_cost = Column(Numeric(14, 2, asdecimal=False), nullable=False, default=0.0)
    payload_json = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    decided_at = Column(DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor = Column(String(48), nullable=False, default="system")  # user | supplybrain | supplyflow | copilot
    action = Column(String(80), nullable=False, index=True)
    entity_type = Column(String(48), nullable=False, default="")
    entity_id = Column(String(48), nullable=False, default="")
    summary = Column(Text, nullable=False)
    details_json = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


# ---------------------------------------------------------------------------
# SupplyOS 3.0 — Historical Inventory Snapshots, Lead-Time Logs & Autopilot
# ---------------------------------------------------------------------------

class InventorySnapshot(Base):
    __tablename__ = "inventory_snapshots"
    __table_args__ = (
        Index("idx_inv_snap_prod_date", "product_id", "snapshot_date"),
    )

    id = Column(Integer, primary_key=True, index=True)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    snapshot_date = Column(Date, nullable=False, index=True)
    quantity_on_hand = Column(Integer, nullable=False, default=0)
    quantity_reserved = Column(Integer, nullable=False, default=0)
    incoming_qty = Column(Integer, nullable=False, default=0)
    daily_demand = Column(Integer, nullable=False, default=0)
    stockout_occurred = Column(Boolean, nullable=False, default=False)
    source = Column(String(32), nullable=False, default="observed")  # observed | simulated_backfill
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class SupplierLeadTimeRecord(Base):
    __tablename__ = "supplier_lead_time_records"

    id = Column(Integer, primary_key=True, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    expected_days = Column(Integer, nullable=False, default=7)
    actual_days = Column(Integer, nullable=False, default=7)
    source = Column(String(32), nullable=False, default="observed")  # observed | simulated_backfill
    recorded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class StockoutEvent(Base):
    __tablename__ = "stockout_events"

    id = Column(Integer, primary_key=True, index=True)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    event_date = Column(Date, nullable=False, index=True)
    unmet_units = Column(Integer, nullable=False, default=0)
    source = Column(String(32), nullable=False, default="observed")  # observed | simulated_backfill
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AutopilotConfig(Base):
    __tablename__ = "autopilot_configs"

    id = Column(Integer, primary_key=True, index=True)
    enabled = Column(Boolean, nullable=False, default=True)
    objective = Column(String(32), nullable=False, default="balanced")  # prevent_stockouts | conserve_cash | balanced
    max_cycle_budget = Column(Numeric(14, 2, asdecimal=False), nullable=False, default=75000.0)
    interval_minutes = Column(Integer, nullable=False, default=15)
    auto_stage_po = Column(Boolean, nullable=False, default=True)
    auto_stage_transfers = Column(Boolean, nullable=False, default=True)
    require_approval = Column(Boolean, nullable=False, default=True)
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AutopilotDecision(Base):
    __tablename__ = "autopilot_decisions"

    id = Column(Integer, primary_key=True, index=True)
    decision_type = Column(String(40), nullable=False)  # replenishment_plan | stock_transfer | anomaly_alert | budget_warning
    title = Column(String(180), nullable=False)
    explanation = Column(Text, nullable=False)
    expected_consequence = Column(Text, nullable=False, default="")
    model_provenance = Column(String(120), nullable=False, default="Prophet + LightGBM + SciPy MILP")
    confidence_pct = Column(Float, nullable=False, default=75.0)
    estimated_cost = Column(Numeric(14, 2, asdecimal=False), nullable=False, default=0.0)
    status = Column(String(24), nullable=False, default="prepared", index=True)  # prepared | approved | rejected | dismissed
    approval_request_id = Column(Integer, ForeignKey("approval_requests.id", ondelete="SET NULL"), nullable=True)
    payload_json = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
