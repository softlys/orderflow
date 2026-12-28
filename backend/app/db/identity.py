from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Entity, Money, TenantEntity, utcnow
from app.db.commerce import scoped


def default_schedule() -> dict[str, Any]:
    return {"days": [0, 1, 2, 3, 4], "start": "09:00", "end": "18:00"}


def default_features() -> dict[str, bool]:
    return dict(imports=True, leads=True, telegram=True, crm=True)


class Organization(Entity):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(150))
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    timezone: Mapped[str] = mapped_column(String(80), default="Europe/Moscow")
    logo_url: Mapped[str | None]
    accent: Mapped[str] = mapped_column(default="#4658D8")
    features: Mapped[dict[str, bool]] = mapped_column(JSONB, default=default_features)
    reminder_minutes: Mapped[int] = mapped_column(default=60)
    auto_assign: Mapped[bool] = mapped_column(default=False)
    delivery_fee: Mapped[Money]
    max_rental_days: Mapped[int] = mapped_column(default=366)
    demo: Mapped[bool] = mapped_column(default=False)


class User(Entity):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str | None]
    name: Mapped[str] = mapped_column(String(150))
    avatar_url: Mapped[str | None]
    active: Mapped[bool] = mapped_column(default=True)


class Membership(TenantEntity):
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("org_id", "user_id"),
        ForeignKeyConstraint(
            ["org_id", "customer_id"],
            ["customers.org_id", "customers.id"],
            name="fk_membership_customer",
            use_alter=True,
        ),
        UniqueConstraint("org_id", "telegram_id"),
        UniqueConstraint("org_id", "customer_id"),
        UniqueConstraint("org_id", "id"),
        CheckConstraint(
            "role IN ('owner','administrator','manager','employee','warehouse','courier','customer')",
            name="valid_membership_role",
        ),
        CheckConstraint(
            "(role = 'customer') = (customer_id IS NOT NULL)", name="customer_membership_link"
        ),
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    customer_id: Mapped[UUID | None]
    telegram_id: Mapped[int | None] = mapped_column(BigInteger)
    active: Mapped[bool] = mapped_column(default=True)
    available: Mapped[bool] = mapped_column(default=True)
    specializations: Mapped[list[str]] = mapped_column(JSONB, default=list)
    schedule: Mapped[dict[str, Any]] = mapped_column(JSONB, default=default_schedule)
    preferences: Mapped[dict[str, bool]] = mapped_column(
        JSONB, default=lambda: dict(web=True, email=False, telegram=True, digest=True)
    )


class LoginSession(TenantEntity):
    __tablename__ = "sessions"
    __table_args__ = (scoped("member_id", "memberships"),)

    member_id: Mapped[UUID] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(index=True)
    revoked: Mapped[bool] = mapped_column(default=False)
    agent: Mapped[str] = mapped_column(String(256))


class LoginAttempt(Entity):
    __tablename__ = "login_attempts"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    success: Mapped[bool]
    agent: Mapped[str] = mapped_column(String(256))


class Invitation(TenantEntity):
    __tablename__ = "invitations"
    __table_args__ = (scoped("member_id", "memberships"),)

    kind: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    used: Mapped[bool] = mapped_column(default=False)
    member_id: Mapped[UUID | None]
    email: Mapped[str] = mapped_column(String(320))
    role: Mapped[str] = mapped_column(String(20))


class Customer(TenantEntity):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "telegram_id"),
        scoped("manager_id", "memberships"),
        scoped("merged_into", "customers"),
        Index("ix_customer_phone", "org_id", "phone"),
        Index("ix_customer_email", "org_id", "email"),
        Index("ix_customer_activity", "org_id", "last_activity"),
        CheckConstraint("phone IS NOT NULL OR email IS NOT NULL", name="customer_contact_required"),
    )
    name: Mapped[str] = mapped_column(String(150))
    last_name: Mapped[str] = mapped_column(String(100), default="")
    company: Mapped[str] = mapped_column(String(180), default="")
    phone: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(320))
    telegram_id: Mapped[int | None] = mapped_column(BigInteger)
    telegram_username: Mapped[str] = mapped_column(String(100), default="")
    source: Mapped[str] = mapped_column(String(32), default="web")
    manager_id: Mapped[UUID | None]
    status: Mapped[str] = mapped_column(String(20), default="active")
    addresses: Mapped[list[str]] = mapped_column(JSONB, default=list)
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list)
    notes: Mapped[str] = mapped_column(default="")
    last_activity: Mapped[datetime] = mapped_column(default=utcnow)
    crm_id: Mapped[str | None] = mapped_column(String(80))
    merged_into: Mapped[UUID | None]
