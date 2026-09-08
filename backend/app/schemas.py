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
