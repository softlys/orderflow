from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import TenantEntity, utcnow
from app.db.commerce import scoped


class IdempotencyKey(TenantEntity):
    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("org_id", "scope", "key"),)
    scope: Mapped[str] = mapped_column(String(96))
    key: Mapped[str] = mapped_column(String(220))
    fingerprint: Mapped[str] = mapped_column(String(64))
    resource_id: Mapped[UUID]


class Comment(TenantEntity):
    __tablename__ = "comments"
    __table_args__ = (Index("ix_comment_target", "org_id", "entity", "entity_id"),)
    entity: Mapped[str] = mapped_column(String(24))
    entity_id: Mapped[UUID]
    author: Mapped[str] = mapped_column(String(150))
    body: Mapped[str]
    internal: Mapped[bool] = mapped_column(default=False)


class Attachment(TenantEntity):
    __tablename__ = "attachments"
    __table_args__ = (Index("ix_attachment_target", "org_id", "entity", "entity_id"),)
    entity: Mapped[str] = mapped_column(String(24))
    entity_id: Mapped[UUID]
    filename: Mapped[str] = mapped_column(String(160))
    mime: Mapped[str] = mapped_column(String(60))
    size: Mapped[int]
    content: Mapped[bytes] = mapped_column(deferred=True)


class AuditLog(TenantEntity):
    __tablename__ = "audit_logs"
    __table_args__ = (
        scoped("member_id", "memberships"),
        Index("ix_audit_subject", "org_id", "entity", "entity_id"),
        Index("ix_audit_date", "org_id", "created_at"),
    )
    member_id: Mapped[UUID | None]
    actor_name: Mapped[str] = mapped_column(String(150))
    entity: Mapped[str] = mapped_column(String(48))
    entity_id: Mapped[UUID]
    action: Mapped[str] = mapped_column(String(100))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class OutboxEvent(TenantEntity):
    __tablename__ = "outbox_events"
    __table_args__ = (
        UniqueConstraint("org_id", "key"),
        Index("ix_pending_events", "status", "available_at"),
    )
    key: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(60))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    available_at: Mapped[datetime] = mapped_column(default=utcnow)
    error: Mapped[str | None] = mapped_column(String(500))
    attempts: Mapped[int] = mapped_column(default=0)


class Notification(TenantEntity):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("org_id", "member_id", "key"),
        scoped("member_id", "memberships"),
        Index("ix_member_alerts", "member_id", "read", "created_at"),
    )
    member_id: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(80))
    key: Mapped[str] = mapped_column(String(240))
    title: Mapped[str] = mapped_column(String(256))
    body: Mapped[str]
    link: Mapped[str] = mapped_column(default="")
    read: Mapped[bool] = mapped_column(default=False)
    visible: Mapped[bool] = mapped_column(default=True)
