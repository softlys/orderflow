"""Provider bindings, local CRM projection, and a durable synchronization journal."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import TenantEntity
from app.db.commerce import scoped


class CRMConnection(TenantEntity):
    __tablename__ = "crm_connections"
    __table_args__ = (UniqueConstraint("org_id", "provider"),)

    provider: Mapped[str] = mapped_column(String(20))
    stages: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    fields: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    responsible_id: Mapped[int | None]
    auto_sync: Mapped[bool] = mapped_column(default=False)


class CRMContact(TenantEntity):
    __tablename__ = "crm_contacts"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        scoped("customer_id", "customers"),
        UniqueConstraint("org_id", "provider", "customer_id"),
        UniqueConstraint("org_id", "provider", "external_id"),
    )

    provider: Mapped[str] = mapped_column(String(20))
    customer_id: Mapped[UUID]
    external_id: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(256))
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(48))


class CRMDeal(TenantEntity):
    __tablename__ = "crm_deals"
    __table_args__ = (
        scoped("order_id", "orders"),
        ForeignKeyConstraint(
            ["org_id", "contact_id"], ["crm_contacts.org_id", "crm_contacts.id"], ondelete="CASCADE"
        ),
        UniqueConstraint("org_id", "provider", "order_id"),
        UniqueConstraint("org_id", "provider", "external_id"),
        Index("ix_crm_deals_org_updated", "org_id", "updated_at"),
    )

    provider: Mapped[str] = mapped_column(String(20))
    order_id: Mapped[UUID]
    contact_id: Mapped[UUID]
    external_id: Mapped[str] = mapped_column(String(80))
    number: Mapped[str] = mapped_column(String(64))
    stage: Mapped[str] = mapped_column(String(80))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3))
    comments: Mapped[str] = mapped_column(default="")
    responsible_id: Mapped[int | None]
    fields: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)


class SyncJob(TenantEntity):
    __tablename__ = "sync_jobs"
    __table_args__ = (
        scoped("order_id", "orders"),
        scoped("member_id", "memberships"),
        UniqueConstraint("org_id", "event_key"),
        CheckConstraint(
            "status in ('queued','processing','completed','failed')", name="sync_job_status"
        ),
        CheckConstraint("direction in ('inbound','outbound')", name="sync_job_direction"),
        Index("ix_sync_jobs_org_status_created", "org_id", "status", "created_at"),
        Index("ix_sync_jobs_org_order", "org_id", "order_id"),
    )

    provider: Mapped[str] = mapped_column(String(20))
    order_id: Mapped[UUID | None]
    member_id: Mapped[UUID | None]
    event_key: Mapped[str] = mapped_column(String(160))
    direction: Mapped[str] = mapped_column(String(20), default="outbound")
    number: Mapped[str | None] = mapped_column(String(64))
    external_id: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    attempts: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(String(500))
