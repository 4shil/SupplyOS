from datetime import date, datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field


class SupplierOut(BaseModel):
    id: int
    code: str
    name: str
    contact_email: str
    phone: str
    country: str
    lead_time_days: int
    reliability_score: float

    model_config = {"from_attributes": True}


class WarehouseOut(BaseModel):
    id: int
    code: str
    name: str
    city: str
    country: str
    address: str
    capacity_units: int
    storage_cost_per_unit: float
    latitude: float
    longitude: float
    dock_count: int
    is_active: bool
    used_units: int = 0
    utilization_pct: float = 0.0

    model_config = {"from_attributes": True}


class ProductCreate(BaseModel):
    sku: str = Field(..., min_length=2, max_length=40)
    name: str = Field(..., min_length=2, max_length=160)
    category: str = Field(..., min_length=2, max_length=40)
    unit: str = Field(default="piece", max_length=24)
    unit_weight_kg: float = Field(default=1.5, gt=0, le=10000)
    unit_cost: float = Field(default=25.0, ge=0, le=10_000_000)
    selling_price: float = Field(default=40.0, ge=0, le=10_000_000)
    min_order_qty: int = Field(default=10, ge=1, le=100000)
    min_stock_threshold: int = Field(default=40, ge=0, le=1000000)
    safety_stock: int = Field(default=25, ge=0, le=1000000)
    supplier_id: Optional[int] = None
    warehouse_id: Optional[int] = None
    aisle: str = Field(default="A", min_length=1, max_length=8)
    rack: int = Field(default=1, ge=1, le=6)
    level: int = Field(default=1, ge=1, le=4)
    bin: int = Field(default=1, ge=1, le=6)
    initial_quantity: int = Field(default=0, ge=0)
    max_capacity: int = Field(default=500, gt=0)


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    category: Optional[str] = Field(default=None, min_length=2, max_length=40)
    unit: Optional[str] = Field(default=None, max_length=24)
    unit_weight_kg: Optional[float] = Field(default=None, gt=0, le=10000)
    unit_cost: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    selling_price: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    min_order_qty: Optional[int] = Field(default=None, ge=1, le=100000)
    min_stock_threshold: Optional[int] = Field(default=None, ge=0, le=1000000)
    safety_stock: Optional[int] = Field(default=None, ge=0, le=1000000)
    supplier_id: Optional[int] = None


class StockAdjustmentRequest(BaseModel):
    warehouse_id: int
    aisle: Optional[str] = None
    rack: Optional[int] = None
    level: Optional[int] = None
    bin: Optional[int] = None
    delta: int = Field(..., description="Positive to add stock, negative to remove stock")
    reference: str = Field(default="MANUAL", max_length=80)
    notes: str = Field(default="", max_length=500)


class LocationAssignRequest(BaseModel):
    warehouse_id: int
    aisle: str = Field(..., min_length=1, max_length=8)
    rack: int = Field(..., ge=1, le=6)
    level: int = Field(..., ge=1, le=4)
    bin: int = Field(..., ge=1, le=6)
    max_capacity: int = Field(default=500, gt=0)


class InventoryItemOut(BaseModel):
    id: int
    warehouse_id: int
    warehouse_code: str
    warehouse_name: str
    product_id: Optional[int]
    sku: Optional[str]
    product_name: Optional[str]
    category: Optional[str]
    unit: Optional[str]
    unit_weight_kg: Optional[float]
    unit_cost: Optional[float] = None
    selling_price: Optional[float] = None
    min_order_qty: Optional[int] = None
    min_stock_threshold: Optional[int]
    safety_stock: Optional[int]
    supplier_id: Optional[int]
    supplier_name: Optional[str]
    supplier_lead_time_days: Optional[int]
    aisle: str
    rack: int
    level: int
    bin: int
    quantity_on_hand: int
    quantity_reserved: int
    available_quantity: int
    max_capacity: int
    is_active: bool
    is_demo: bool
    is_archived: bool = False
    status_color: Literal["green", "yellow", "red", "blue", "grey"]
    status_label: str
    updated_at: datetime


class StockMovementOut(BaseModel):
    id: int
    warehouse_id: int
    warehouse_name: str
    product_id: int
    sku: str
    product_name: str
    movement_type: str
    quantity_delta: int
    quantity_after: int
    reference: str
    notes: str
    is_demo: bool
    is_archived: bool = False
    created_at: datetime


class OrderItemInput(BaseModel):
    product_id: int
    quantity: int = Field(..., gt=0)


class OrderCreate(BaseModel):
    direction: Literal["inbound", "outbound"]
    warehouse_id: int
    supplier_id: Optional[int] = None
    counterpart_name: str = Field(..., min_length=2, max_length=160)
    destination_city: str = Field(..., min_length=2, max_length=80)
    destination_country: str = Field(default="", max_length=80)
    priority: Literal["normal", "urgent"] = "normal"
    expected_date: date
    carrier: str = Field(default="SupplyOS Freight", max_length=80)
    dock_number: int = Field(default=1, ge=1, le=6)
    truck_code: str = Field(default="TRK-101", max_length=32)
    notes: str = Field(default="", max_length=500)
    items: list[OrderItemInput] = Field(..., min_length=1)


class OrderStatusUpdate(BaseModel):
    status: Literal["pending", "confirmed", "in_transit", "delivered", "cancelled"]
    shipment_status: Optional[Literal["scheduled", "loading", "in_transit", "delivered", "delayed"]] = None


class OrderItemOut(BaseModel):
    id: int
    product_id: int
    sku: str
    product_name: str
    quantity: int
    unit_weight_kg: float
    total_weight_kg: float


class ShipmentOut(BaseModel):
    id: int
    shipment_number: str
    carrier: str
    dock_number: int
    truck_code: str
    total_cargo_qty: int
    total_weight_kg: float
    status: str
    destination: str
    eta_date: date
    dispatched_at: Optional[datetime]
    delivered_at: Optional[datetime]


class OrderOut(BaseModel):
    id: int
    order_number: str
    direction: str
    warehouse_id: int
    warehouse_name: str
    supplier_id: Optional[int]
    counterpart_name: str
    destination_city: str
    destination_country: str
    status: str
    priority: str
    expected_date: date
    completed_at: Optional[datetime]
    notes: str
    is_demo: bool
    is_archived: bool = False
    created_at: datetime
    items: list[OrderItemOut]
    shipment: Optional[ShipmentOut]


class ForecastPointOut(BaseModel):
    date: date
    kind: str
    actual: Optional[float]
    yhat: float
    yhat_lower: float
    yhat_upper: float
    baseline_yhat: Optional[float]


class ProductForecastOut(BaseModel):
    product_id: int
    sku: str
    product_name: str
    category: str
    model_status: str
    model_type: str
    trained_at: Optional[datetime]
    train_rows: int
    test_rows: int
    mae: Optional[float]
    rmse: Optional[float]
    wape: Optional[float]
    baseline_mae: Optional[float]
    baseline_rmse: Optional[float]
    baseline_wape: Optional[float]
    trend_direction: str
    trend_slope: float
    forecast_7d_total: float
    forecast_30d_total: float
    baseline_7d_total: float
    baseline_30d_total: float
    warning_message: Optional[str]
    points: list[ForecastPointOut]


class StockRiskOut(BaseModel):
    product_id: int
    sku: str
    product_name: str
    category: str
    warehouse_id: int
    warehouse_name: str
    current_available: int
    incoming_qty: int
    min_stock_threshold: int
    safety_stock: int
    supplier_lead_time_days: int
    avg_daily_forecast: float
    forecast_7d_demand: float
    forecast_30d_demand: float
    coverage_days: Optional[float]
    expected_stockout_date: Optional[date]
    severity: Literal["critical", "high", "medium", "healthy", "excess", "inactive"]
    rack_color: Literal["green", "yellow", "red", "blue", "grey"]
    calculation_basis: str
    recommended_reorder_qty: int
    recommendation_reason: str


class CopilotConfigIn(BaseModel):
    api_endpoint: str = Field(..., min_length=4, max_length=300)
    api_key: Optional[str] = Field(default=None, max_length=300)
    model: str = Field(..., min_length=1, max_length=100)


class CopilotConfigOut(BaseModel):
    api_endpoint: str
    model: str
    has_api_key: bool
    masked_key: str


class CopilotQueryIn(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    warehouse_id: Optional[int] = None
    page_context: Optional[str] = None
    history: list[dict] = Field(default_factory=list)


class CopilotQueryOut(BaseModel):
    answer: str
    mode: Literal["external_llm", "local_grounded_fallback"]
    model_used: str
    context_summary: dict
    proposed_action: Optional[dict] = None
    cards: list[dict] = Field(default_factory=list)
    navigate_to: Optional[str] = None
