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
