"""Untrusted inbound text stays separate from verified orders."""

from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import TenantEntity
from app.db.commerce import scoped


class Lead(TenantEntity):
    __tablename__ = "leads"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        scoped("customer_id", "customers"),
        scoped("manager_id", "memberships"),
        scoped("order_id", "orders"),
        UniqueConstraint("org_id", "source", "external_id"),
        UniqueConstraint("org_id", "order_id"),
        CheckConstraint(
            "(status = 'review' AND order_id IS NULL) OR "
            "(status = 'converted' AND order_id IS NOT NULL)",
            name="lead_conversion",
        ),
        Index("ix_leads_org_status_created", "org_id", "status", "created_at"),
        Index("ix_leads_org_created", "org_id", "created_at"),
        Index("ix_leads_org_customer", "org_id", "customer_id"),
    )

    source: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str | None] = mapped_column(String(120))
    customer_id: Mapped[UUID | None]
    manager_id: Mapped[UUID | None]
    message: Mapped[str] = mapped_column(String(4000))
    status: Mapped[str] = mapped_column(String(16), default="review")
    draft_reply: Mapped[str] = mapped_column(String(4000))
    warning: Mapped[str | None] = mapped_column(String(500))
    order_id: Mapped[UUID | None]


class AIExtraction(TenantEntity):
    __tablename__ = "ai_extractions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "lead_id"], ["leads.org_id", "leads.id"], ondelete="CASCADE"
        ),
        UniqueConstraint("org_id", "lead_id"),
    )

    lead_id: Mapped[UUID]
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str | None] = mapped_column(String(128))
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)


class AIUsage(TenantEntity):
    __tablename__ = "ai_usage"
    __table_args__ = (UniqueConstraint("org_id", "day"),)

    day: Mapped[date]
    calls: Mapped[int] = mapped_column(default=0)
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
