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
