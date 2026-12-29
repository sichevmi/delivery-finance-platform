from datetime import datetime

from app.core.database import Base
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import relationship


class Shift(Base):
    __tablename__ = "shifts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=True)

    start_time = Column(String, nullable=True)
    end_time = Column(String, nullable=True)
    paused_at = Column(String, nullable=True)
    resumed_at = Column(String, nullable=True)
    duration_seconds = Column(Integer, default=0)
    total_distance = Column(Float, default=0)
    total_idle_distance = Column(Float, default=0)
    total_order_time_seconds = Column(Integer, default=0)
    orders_count = Column(Integer, default=0)
    total_income = Column(Float, default=0)
    total_expenses = Column(Float, default=0)
    net_profit = Column(Float, default=0)
    status = Column(String, default="active")

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    orders = relationship("Order", back_populates="shift", cascade="all, delete-orphan")


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("uq_orders_user_client_uuid", "user_id", "client_uuid", unique=True),
        Index("ix_orders_user_status", "user_id", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    local_id = Column(Integer, nullable=True)
    # Идемпотентный ключ upsert'а заказа (совпадает с draftId на mobile).
    # NULL у legacy-заказов: в unique-индексе NULL не конфликтует.
    client_uuid = Column(String(36), nullable=True)
    user_id = Column(Integer, nullable=True)
    shift_id = Column(Integer, ForeignKey("shifts.id"), nullable=True)

    service_name = Column(String, nullable=True)
    coefficient = Column(Float, default=1.0)
    delivery_number = Column(Integer, default=1)
    total_distance = Column(Float, default=0)
    total_income = Column(Float, default=0)
    total_expenses = Column(Float, default=0)
    net_profit = Column(Float, default=0)
    shop_address = Column(String(500), nullable=True)
    status = Column(String, default="active")

    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # start_at - начало заказа (старт маршрута), end_at - завершение заказа.
    start_at = Column(DateTime, nullable=True)
    end_at = Column(DateTime, nullable=True)

    shift = relationship("Shift", back_populates="orders")
    deliveries = relationship("Delivery", back_populates="order", cascade="all, delete-orphan")


class Delivery(Base):
    __tablename__ = "deliveries"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)

    number = Column(Integer, default=0)
    weight = Column(Float, default=0)
    distance_to_shop = Column(Float, default=0)
    distance_to_client = Column(Float, default=0)
    # Платный пробег без объезда — введённый вручную «Пробег по системе заказчика»
    # (режим «Объезд»). NULL — объезда не было, для дохода используется
    # фактический distance_to_client.
    paid_distance_no_bypass = Column(Float, nullable=True)
    tip = Column(Float, default=0.0)
    status = Column(String, default="completed")

    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # start_at - начало сегмента «К клиенту», end_at - завершение доставки.
    start_at = Column(DateTime, nullable=True)
    end_at = Column(DateTime, nullable=True)

    order = relationship("Order", back_populates="deliveries")


# ============================================================
# СПРАВОЧНИКИ
# ============================================================


class Settings(Base):
    __tablename__ = "settings"

    id = Column(Integer, primary_key=True, index=True)
    fuel_consumption = Column(Float, default=10.0)
    fuel_price = Column(Float, default=50.0)
    repair_cost = Column(Float, default=2.0)
    additional_costs = Column(Float, default=0.0)
    version = Column(Integer, default=1)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Pricing(Base):
    __tablename__ = "pricing"

    id = Column(Integer, primary_key=True, index=True)
    receiving_fee = Column(Float, default=50.0)
    delivery_fee = Column(Float, default=100.0)
    price_per_kg = Column(Float, default=5.0)
    price_per_km = Column(Float, default=10.0)
    base_coefficient = Column(Float, default=1.0)
    version = Column(Integer, default=1)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class X5Settings(Base):
    __tablename__ = "x5_settings"

    id = Column(Integer, primary_key=True, index=True)
    pickup_price = Column(Float, default=250.0)
    delivery_price = Column(Float, default=150.0)
    per_km_price = Column(Float, default=25.0)
    per_kg_price = Column(Float, default=10.0)
    version = Column(Integer, default=1)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class MagnitSettings(Base):
    __tablename__ = "magnit_settings"

    id = Column(Integer, primary_key=True, index=True)
    pickup_price = Column(Float, default=250.0)
    delivery_price = Column(Float, default=150.0)
    per_km_price = Column(Float, default=25.0)
    per_kg_price = Column(Float, default=10.0)
    version = Column(Integer, default=1)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
