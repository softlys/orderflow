"""DataBridge staging records. A successful confirmation claims a content key once."""

from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import TenantEntity
from app.db.commerce import scoped


class ImportJob(TenantEntity):
    __tablename__ = "import_jobs"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        scoped("author_id", "memberships"),
        UniqueConstraint("org_id", "confirmed_key"),
        CheckConstraint("entity in ('customers','orders','equipment')", name="import_entity"),
        CheckConstraint(
            "status in ('preview','validating','ready','queued','processing','completed','failed')",
            name="import_status",
        ),
        CheckConstraint("total >= 0 AND processed BETWEEN 0 AND total", name="import_progress"),
        Index("ix_import_jobs_org_status_time", "org_id", "status", "created_at"),
    )

    author_id: Mapped[UUID]
    filename: Mapped[str] = mapped_column(String(180))
    entity: Mapped[str] = mapped_column(String(20))
    sheet: Mapped[str] = mapped_column(String(256))
    content_key: Mapped[str] = mapped_column(String(64))
    confirmed_key: Mapped[str | None] = mapped_column(String(64))
    headers: Mapped[list[str]] = mapped_column(JSONB)
    mapping: Mapped[dict[str, str]] = mapped_column(JSONB)
    mode: Mapped[str] = mapped_column(String(20), default="create")
    status: Mapped[str] = mapped_column(String(20), default="preview")
    revision: Mapped[int] = mapped_column(default=0)
    total: Mapped[int]
    valid: Mapped[int] = mapped_column(default=0)
    invalid: Mapped[int] = mapped_column(default=0)
    duplicates: Mapped[int] = mapped_column(default=0)
    processed: Mapped[int] = mapped_column(default=0)
    created: Mapped[int] = mapped_column(default=0)
    updated: Mapped[int] = mapped_column(default=0)
    skipped: Mapped[int] = mapped_column(default=0)
    message: Mapped[str | None] = mapped_column(String(500))


class ImportRow(TenantEntity):
    __tablename__ = "import_rows"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "job_id"], ["import_jobs.org_id", "import_jobs.id"], ondelete="CASCADE"
        ),
        UniqueConstraint("job_id", "row_number"),
        Index("ix_import_rows_batch", "org_id", "job_id", "status", "row_number"),
        Index("ix_import_rows_keys", "identity_keys", postgresql_using="gin"),
    )

    job_id: Mapped[UUID]
    row_number: Mapped[int]
    raw: Mapped[list[str]] = mapped_column(JSONB)
    normalized: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    identity_keys: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    target_id: Mapped[UUID | None]


class ImportIssue(TenantEntity):
    __tablename__ = "import_issues"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "job_id"], ["import_jobs.org_id", "import_jobs.id"], ondelete="CASCADE"
        ),
        Index("ix_import_issues_rows", "org_id", "job_id", "row"),
    )

    job_id: Mapped[UUID]
    row: Mapped[int]
    field: Mapped[str] = mapped_column(String(128))
    value: Mapped[str] = mapped_column(String(2048))
    message: Mapped[str] = mapped_column(String(500))
    suggestion: Mapped[str] = mapped_column(String(500))


class ImportTemplate(TenantEntity):
    __tablename__ = "import_templates"
    __table_args__ = (UniqueConstraint("org_id", "entity", "name"),)

    name: Mapped[str] = mapped_column(String(80))
    entity: Mapped[str] = mapped_column(String(20))
    mapping: Mapped[dict[str, str]] = mapped_column(JSONB)
