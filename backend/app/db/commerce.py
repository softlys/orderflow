from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Money, TenantEntity


def scoped(column: str, table: str) -> ForeignKeyConstraint:
    """Composite keys also reject cross-organization references from direct writes."""
    return ForeignKeyConstraint(["org_id", column], [table + ".org_id", table + ".id"])


class Category(TenantEntity):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("org_id", "name"), UniqueConstraint("org_id", "id"))
    name: Mapped[str] = mapped_column(String(120))


class Equipment(TenantEntity):
    __tablename__ = "equipment"
    __table_args__ = (
        UniqueConstraint("org_id", "sku"),
        UniqueConstraint("org_id", "serial_number"),
        UniqueConstraint("org_id", "id"),
        scoped("category_id", "categories"),
        CheckConstraint("quantity >= 0 AND damaged BETWEEN 0 AND quantity", name="physical_stock"),
        CheckConstraint(
            "daily_rate >= 0 AND weekly_rate >= 0 AND deposit >= 0", name="equipment_prices"
        ),
        CheckConstraint("serial_number IS NULL OR quantity <= 1", name="individual_stock"),
        CheckConstraint(
            "status IN ('available','maintenance','damaged','retired')", name="equipment_condition"
        ),
    )
    category_id: Mapped[UUID] = mapped_column(index=True)
    sku: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int]
    damaged: Mapped[int] = mapped_column(default=0)
    daily_rate: Mapped[Money]
    weekly_rate: Mapped[Money]
    deposit: Mapped[Money]
    status: Mapped[str] = mapped_column(String(20), default="available")
    location: Mapped[str] = mapped_column(String(200), default="")
    description: Mapped[str] = mapped_column(default="")
    image_url: Mapped[str | None]
    serial_number: Mapped[str | None] = mapped_column(String(100))
    specs: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    last_service: Mapped[date | None]


class OrderCounter(TenantEntity):
    __tablename__ = "order_counters"
    __table_args__ = (UniqueConstraint("org_id", "year"),)
    year: Mapped[int]
    value: Mapped[int]


class Order(TenantEntity):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "number"),
        UniqueConstraint("org_id", "source", "external_id"),
        UniqueConstraint("org_id", "crm_id"),
        Index("ix_order_dates", "org_id", "start_date", "end_date"),
        Index("ix_order_created", "org_id", "created_at"),
        Index("ix_order_customer", "org_id", "customer_id", "created_at"),
        Index("ix_order_status", "org_id", "status", "deadline"),
        Index("ix_order_assignee", "org_id", "assignee_id", "status"),
        CheckConstraint(
            "status IN ('new','clarification','confirmed','assigned','preparing','ready','delivering','issued','awaiting_return','returned','completed','cancelled')",
            name="order_status",
        ),
        CheckConstraint("end_date > start_date", name="rental_dates"),
        CheckConstraint(
            "subtotal >= 0 AND discount BETWEEN 0 AND subtotal AND delivery_fee >= 0 AND deposit >= 0 AND total = subtotal + delivery_fee - discount",
            name="order_money",
        ),
        scoped("customer_id", "customers"),
        scoped("manager_id", "memberships"),
        scoped("assignee_id", "memberships"),
    )
    number: Mapped[str] = mapped_column(String(40))
    customer_id: Mapped[UUID]
    manager_id: Mapped[UUID | None]
    assignee_id: Mapped[UUID | None]
    start_date: Mapped[date]
    end_date: Mapped[date]
    deadline: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    currency: Mapped[str] = mapped_column(String(3))
    subtotal: Mapped[Money]
    discount: Mapped[Money]
    delivery_fee: Mapped[Money]
    deposit: Mapped[Money]
    total: Mapped[Money]
    paid: Mapped[Money]
    deposit_held: Mapped[Money]
    payment_status: Mapped[str] = mapped_column(String(16), default="unpaid")
    address: Mapped[str] = mapped_column(default="")
    notes: Mapped[str] = mapped_column(default="")
    cancel_reason: Mapped[str | None]
    status: Mapped[str] = mapped_column(String(24), default="new")
    source: Mapped[str] = mapped_column(String(32), default="web")
    priority: Mapped[str] = mapped_column(String(12), default="normal")
    version: Mapped[int] = mapped_column(default=1)
    external_id: Mapped[str | None] = mapped_column(String(128))
    crm_id: Mapped[str | None] = mapped_column(String(80))
    possible_duplicate_id: Mapped[UUID | None] = mapped_column(ForeignKey("orders.id"))
    fingerprint: Mapped[str] = mapped_column(String(64), index=True, default="")


class OrderItem(TenantEntity):
    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "equipment_id"),
        scoped("order_id", "orders"),
        scoped("equipment_id", "equipment"),
        CheckConstraint(
            "quantity > 0 AND daily_rate >= 0 AND weekly_rate >= 0 AND unit_price >= 0 AND total=quantity*unit_price AND deposit >= 0",
            name="line_value",
        ),
    )
    order_id: Mapped[UUID]
    equipment_id: Mapped[UUID]
    quantity: Mapped[int]
    name: Mapped[str] = mapped_column(String(200))
    sku: Mapped[str] = mapped_column(String(64))
    daily_rate: Mapped[Money]
    weekly_rate: Mapped[Money]
    unit_price: Mapped[Money]
    total: Mapped[Money]
    deposit: Mapped[Money]


class OrderHistory(TenantEntity):
    __tablename__ = "order_status_history"
    __table_args__ = (scoped("order_id", "orders"),)
    order_id: Mapped[UUID] = mapped_column(index=True)
    actor_name: Mapped[str] = mapped_column(String(150))
    status: Mapped[str] = mapped_column(String(24))
    reason: Mapped[str | None]


class Reservation(TenantEntity):
    """One line tracks both the booking and its physical issue and returns."""

    __tablename__ = "reservations"
    __table_args__ = (
        UniqueConstraint("order_id", "equipment_id"),
        scoped("order_id", "orders"),
        scoped("equipment_id", "equipment"),
        Index("ix_stock_period", "org_id", "equipment_id", "status", "start_date", "end_date"),
        CheckConstraint(
            "quantity>0 AND returned BETWEEN 0 AND quantity AND end_date > start_date",
            name="physical_rental",
        ),
        CheckConstraint(
            "status IN ('reserved','issued','returned','cancelled')", name="reservation_status"
        ),
    )
    order_id: Mapped[UUID]
    equipment_id: Mapped[UUID]
    quantity: Mapped[int]
    returned: Mapped[int] = mapped_column(default=0)
    start_date: Mapped[date]
    end_date: Mapped[date]
    status: Mapped[str] = mapped_column(default="reserved")
    issued_at: Mapped[datetime | None]
    returned_at: Mapped[datetime | None]


class Movement(TenantEntity):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        scoped("equipment_id", "equipment"),
        scoped("order_id", "orders"),
    )
    equipment_id: Mapped[UUID] = mapped_column(index=True)
    order_id: Mapped[UUID | None]
    kind: Mapped[str] = mapped_column(String(32))
    quantity: Mapped[int]
    note: Mapped[str] = mapped_column(default="")


class Task(TenantEntity):
    __tablename__ = "tasks"
    __table_args__ = (
        scoped("order_id", "orders"),
        scoped("assignee_id", "memberships"),
        Index("ix_task_assignee", "org_id", "assignee_id", "status", "deadline"),
        CheckConstraint(
            "status IN ('new','accepted','in_progress','review','done','rework','cancelled')",
            name="task_status",
        ),
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(default="")
    order_id: Mapped[UUID | None] = mapped_column(index=True)
    assignee_id: Mapped[UUID]
    deadline: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    priority: Mapped[str] = mapped_column(String(12), default="normal")
    status: Mapped[str] = mapped_column(String(20), default="new")
    checklist: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    version: Mapped[int] = mapped_column(default=1)
    rework: Mapped[int] = mapped_column(default=0)


class Payment(TenantEntity):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(
            "amount > 0 AND kind IN ('payment','refund','deposit','deposit_return')",
            name="payment_value",
        ),
        scoped("order_id", "orders"),
        Index("ix_payments_period", "org_id", "created_at"),
    )
    order_id: Mapped[UUID] = mapped_column(index=True)
    amount: Mapped[Money]
    kind: Mapped[str] = mapped_column(String(20))
    voided: Mapped[bool] = mapped_column(default=False)
    note: Mapped[str] = mapped_column(default="")
    void_reason: Mapped[str | None]
