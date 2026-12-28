"""tenant core and integration ledgers

Revision 0001
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("timezone", sa.String(length=80), nullable=False),
        sa.Column("logo_url", sa.String(), nullable=True),
        sa.Column("accent", sa.String(), nullable=False),
        sa.Column("features", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reminder_minutes", sa.Integer(), nullable=False),
        sa.Column("auto_assign", sa.Boolean(), nullable=False),
        sa.Column("delivery_fee", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("max_rental_days", sa.Integer(), nullable=False),
        sa.Column("demo", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organizations")),
    )
    op.create_table(
        "users",
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=True),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("avatar_url", sa.String(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "ai_usage",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("calls", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_ai_usage_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_usage")),
        sa.UniqueConstraint("org_id", "day", name=op.f("uq_ai_usage_org_id_day")),
    )
    op.create_index(op.f("ix_ai_usage_org_id"), "ai_usage", ["org_id"], unique=False)
    op.create_table(
        "attachments",
        sa.Column("entity", sa.String(length=24), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("filename", sa.String(length=160), nullable=False),
        sa.Column("mime", sa.String(length=60), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_attachments_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attachments")),
    )
    op.create_index(
        "ix_attachment_target", "attachments", ["org_id", "entity", "entity_id"], unique=False
    )
    op.create_index(op.f("ix_attachments_org_id"), "attachments", ["org_id"], unique=False)
    op.create_table(
        "categories",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_categories_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categories")),
        sa.UniqueConstraint("org_id", "id", name=op.f("uq_categories_org_id_id")),
        sa.UniqueConstraint("org_id", "name", name=op.f("uq_categories_org_id_name")),
    )
    op.create_index(op.f("ix_categories_org_id"), "categories", ["org_id"], unique=False)
    op.create_table(
        "comments",
        sa.Column("entity", sa.String(length=24), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("author", sa.String(length=150), nullable=False),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("internal", sa.Boolean(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_comments_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_comments")),
    )
    op.create_index(
        "ix_comment_target", "comments", ["org_id", "entity", "entity_id"], unique=False
    )
    op.create_index(op.f("ix_comments_org_id"), "comments", ["org_id"], unique=False)
    op.create_table(
        "crm_connections",
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("stages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("fields", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("responsible_id", sa.Integer(), nullable=True),
        sa.Column("auto_sync", sa.Boolean(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_crm_connections_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_crm_connections")),
        sa.UniqueConstraint("org_id", "provider", name=op.f("uq_crm_connections_org_id_provider")),
    )
    op.create_index(op.f("ix_crm_connections_org_id"), "crm_connections", ["org_id"], unique=False)
    op.create_table(
        "idempotency_keys",
        sa.Column("scope", sa.String(length=96), nullable=False),
        sa.Column("key", sa.String(length=220), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_idempotency_keys_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_idempotency_keys")),
        sa.UniqueConstraint(
            "org_id", "scope", "key", name=op.f("uq_idempotency_keys_org_id_scope_key")
        ),
    )
    op.create_index(
        op.f("ix_idempotency_keys_org_id"), "idempotency_keys", ["org_id"], unique=False
    )
    op.create_table(
        "import_templates",
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("entity", sa.String(length=20), nullable=False),
        sa.Column("mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_import_templates_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_templates")),
        sa.UniqueConstraint(
            "org_id", "entity", "name", name=op.f("uq_import_templates_org_id_entity_name")
        ),
    )
    op.create_index(
        op.f("ix_import_templates_org_id"), "import_templates", ["org_id"], unique=False
    )
    op.create_table(
        "login_attempts",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("agent", sa.String(length=256), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_login_attempts_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_login_attempts")),
    )
    op.create_index(op.f("ix_login_attempts_user_id"), "login_attempts", ["user_id"], unique=False)
    op.create_table(
        "memberships",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=True),
        sa.Column("telegram_id", sa.BigInteger(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("available", sa.Boolean(), nullable=False),
        sa.Column("specializations", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("schedule", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("preferences", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(role = 'customer') = (customer_id IS NOT NULL)", name="customer_membership_link"
        ),
        sa.CheckConstraint(
            "role IN ('owner','administrator','manager','employee','warehouse','courier','customer')",
            name="valid_membership_role",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_memberships_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_memberships_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_memberships")),
        sa.UniqueConstraint(
            "org_id", "customer_id", name=op.f("uq_memberships_org_id_customer_id")
        ),
        sa.UniqueConstraint("org_id", "id", name=op.f("uq_memberships_org_id_id")),
        sa.UniqueConstraint(
            "org_id", "telegram_id", name=op.f("uq_memberships_org_id_telegram_id")
        ),
        sa.UniqueConstraint("org_id", "user_id", name=op.f("uq_memberships_org_id_user_id")),
    )
    op.create_index(op.f("ix_memberships_org_id"), "memberships", ["org_id"], unique=False)
    op.create_index(op.f("ix_memberships_user_id"), "memberships", ["user_id"], unique=False)
    op.create_table(
        "order_counters",
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_order_counters_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_counters")),
        sa.UniqueConstraint("org_id", "year", name=op.f("uq_order_counters_org_id_year")),
    )
    op.create_index(op.f("ix_order_counters_org_id"), "order_counters", ["org_id"], unique=False)
    op.create_table(
        "outbox_events",
        sa.Column("key", sa.String(length=300), nullable=False),
        sa.Column("kind", sa.String(length=60), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_outbox_events_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox_events")),
        sa.UniqueConstraint("org_id", "key", name=op.f("uq_outbox_events_org_id_key")),
    )
    op.create_index(op.f("ix_outbox_events_org_id"), "outbox_events", ["org_id"], unique=False)
    op.create_index("ix_pending_events", "outbox_events", ["status", "available_at"], unique=False)
    op.create_table(
        "telegram_receipts",
        sa.Column("bot_id", sa.BigInteger(), nullable=False),
        sa.Column("event_id", sa.String(length=96), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_telegram_receipts_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_telegram_receipts")),
        sa.UniqueConstraint("org_id", "bot_id", "event_id", name="uq_telegram_receipt"),
    )
    op.create_index(
        op.f("ix_telegram_receipts_org_id"), "telegram_receipts", ["org_id"], unique=False
    )
    op.create_table(
        "audit_logs",
        sa.Column("member_id", sa.Uuid(), nullable=True),
        sa.Column("actor_name", sa.String(length=150), nullable=False),
        sa.Column("entity", sa.String(length=48), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "member_id"],
            ["memberships.org_id", "memberships.id"],
            name=op.f("fk_audit_logs_org_id_member_id_memberships"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_audit_logs_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index("ix_audit_date", "audit_logs", ["org_id", "created_at"], unique=False)
    op.create_index(op.f("ix_audit_logs_org_id"), "audit_logs", ["org_id"], unique=False)
    op.create_index(
        "ix_audit_subject", "audit_logs", ["org_id", "entity", "entity_id"], unique=False
    )
    op.create_table(
        "customers",
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("company", sa.String(length=180), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("telegram_id", sa.BigInteger(), nullable=True),
        sa.Column("telegram_username", sa.String(length=100), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("manager_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("addresses", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tags", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("notes", sa.String(), nullable=False),
        sa.Column("last_activity", sa.DateTime(timezone=True), nullable=False),
        sa.Column("crm_id", sa.String(length=80), nullable=True),
        sa.Column("merged_into", sa.Uuid(), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "phone IS NOT NULL OR email IS NOT NULL", name="customer_contact_required"
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "manager_id"],
            ["memberships.org_id", "memberships.id"],
            name=op.f("fk_customers_org_id_manager_id_memberships"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "merged_into"],
            ["customers.org_id", "customers.id"],
            name=op.f("fk_customers_org_id_merged_into_customers"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_customers_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customers")),
        sa.UniqueConstraint("org_id", "id", name=op.f("uq_customers_org_id_id")),
        sa.UniqueConstraint("org_id", "telegram_id", name=op.f("uq_customers_org_id_telegram_id")),
    )
    op.create_index("ix_customer_activity", "customers", ["org_id", "last_activity"], unique=False)
    op.create_index("ix_customer_email", "customers", ["org_id", "email"], unique=False)
    op.create_index("ix_customer_phone", "customers", ["org_id", "phone"], unique=False)
    op.create_index(op.f("ix_customers_org_id"), "customers", ["org_id"], unique=False)
    op.create_table(
        "equipment",
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("damaged", sa.Integer(), nullable=False),
        sa.Column("daily_rate", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("weekly_rate", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("deposit", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("image_url", sa.String(), nullable=True),
        sa.Column("serial_number", sa.String(length=100), nullable=True),
        sa.Column("specs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("last_service", sa.Date(), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('available','maintenance','damaged','retired')", name="equipment_condition"
        ),
        sa.CheckConstraint(
            "daily_rate >= 0 AND weekly_rate >= 0 AND deposit >= 0", name="equipment_prices"
        ),
        sa.CheckConstraint(
            "quantity >= 0 AND damaged BETWEEN 0 AND quantity", name="physical_stock"
        ),
        sa.CheckConstraint("serial_number IS NULL OR quantity <= 1", name="individual_stock"),
        sa.ForeignKeyConstraint(
            ["org_id", "category_id"],
            ["categories.org_id", "categories.id"],
            name=op.f("fk_equipment_org_id_category_id_categories"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_equipment_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_equipment")),
        sa.UniqueConstraint("org_id", "id", name=op.f("uq_equipment_org_id_id")),
        sa.UniqueConstraint(
            "org_id", "serial_number", name=op.f("uq_equipment_org_id_serial_number")
        ),
        sa.UniqueConstraint("org_id", "sku", name=op.f("uq_equipment_org_id_sku")),
    )
    op.create_index(op.f("ix_equipment_category_id"), "equipment", ["category_id"], unique=False)
    op.create_index(op.f("ix_equipment_org_id"), "equipment", ["org_id"], unique=False)
    op.create_table(
        "import_jobs",
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("filename", sa.String(length=180), nullable=False),
        sa.Column("entity", sa.String(length=20), nullable=False),
        sa.Column("sheet", sa.String(length=256), nullable=False),
        sa.Column("content_key", sa.String(length=64), nullable=False),
        sa.Column("confirmed_key", sa.String(length=64), nullable=True),
        sa.Column("headers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("valid", sa.Integer(), nullable=False),
        sa.Column("invalid", sa.Integer(), nullable=False),
        sa.Column("duplicates", sa.Integer(), nullable=False),
        sa.Column("processed", sa.Integer(), nullable=False),
        sa.Column("created", sa.Integer(), nullable=False),
        sa.Column("updated", sa.Integer(), nullable=False),
        sa.Column("skipped", sa.Integer(), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("entity in ('customers','orders','equipment')", name="import_entity"),
        sa.CheckConstraint(
            "status in ('preview','validating','ready','queued','processing','completed','failed')",
            name="import_status",
        ),
        sa.CheckConstraint("total >= 0 AND processed BETWEEN 0 AND total", name="import_progress"),
        sa.ForeignKeyConstraint(
            ["org_id", "author_id"],
            ["memberships.org_id", "memberships.id"],
            name=op.f("fk_import_jobs_org_id_author_id_memberships"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_import_jobs_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_jobs")),
        sa.UniqueConstraint(
            "org_id", "confirmed_key", name=op.f("uq_import_jobs_org_id_confirmed_key")
        ),
        sa.UniqueConstraint("org_id", "id", name=op.f("uq_import_jobs_org_id_id")),
    )
    op.create_index(op.f("ix_import_jobs_org_id"), "import_jobs", ["org_id"], unique=False)
    op.create_index(
        "ix_import_jobs_org_status_time",
        "import_jobs",
        ["org_id", "status", "created_at"],
        unique=False,
    )
    op.create_table(
        "invitations",
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used", sa.Boolean(), nullable=False),
        sa.Column("member_id", sa.Uuid(), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "member_id"],
            ["memberships.org_id", "memberships.id"],
            name=op.f("fk_invitations_org_id_member_id_memberships"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_invitations_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invitations")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_invitations_token_hash")),
    )
    op.create_index(op.f("ix_invitations_org_id"), "invitations", ["org_id"], unique=False)
    op.create_table(
        "notifications",
        sa.Column("member_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=80), nullable=False),
        sa.Column("key", sa.String(length=240), nullable=False),
        sa.Column("title", sa.String(length=256), nullable=False),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("link", sa.String(), nullable=False),
        sa.Column("read", sa.Boolean(), nullable=False),
        sa.Column("visible", sa.Boolean(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "member_id"],
            ["memberships.org_id", "memberships.id"],
            name=op.f("fk_notifications_org_id_member_id_memberships"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_notifications_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        sa.UniqueConstraint(
            "org_id", "member_id", "key", name=op.f("uq_notifications_org_id_member_id_key")
        ),
    )
    op.create_index(
        "ix_member_alerts", "notifications", ["member_id", "read", "created_at"], unique=False
    )
    op.create_index(op.f("ix_notifications_org_id"), "notifications", ["org_id"], unique=False)
    op.create_table(
        "sessions",
        sa.Column("member_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("csrf_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked", sa.Boolean(), nullable=False),
        sa.Column("agent", sa.String(length=256), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "member_id"],
            ["memberships.org_id", "memberships.id"],
            name=op.f("fk_sessions_org_id_member_id_memberships"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_sessions_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_sessions_token_hash")),
    )
    op.create_index(op.f("ix_sessions_expires_at"), "sessions", ["expires_at"], unique=False)
    op.create_index(op.f("ix_sessions_member_id"), "sessions", ["member_id"], unique=False)
    op.create_index(op.f("ix_sessions_org_id"), "sessions", ["org_id"], unique=False)
    op.create_table(
        "crm_contacts",
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("external_id", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("phone", sa.String(length=48), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "customer_id"],
            ["customers.org_id", "customers.id"],
            name=op.f("fk_crm_contacts_org_id_customer_id_customers"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_crm_contacts_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_crm_contacts")),
        sa.UniqueConstraint("org_id", "id", name=op.f("uq_crm_contacts_org_id_id")),
        sa.UniqueConstraint(
            "org_id",
            "provider",
            "customer_id",
            name=op.f("uq_crm_contacts_org_id_provider_customer_id"),
        ),
        sa.UniqueConstraint(
            "org_id",
            "provider",
            "external_id",
            name=op.f("uq_crm_contacts_org_id_provider_external_id"),
        ),
    )
    op.create_index(op.f("ix_crm_contacts_org_id"), "crm_contacts", ["org_id"], unique=False)
    op.create_table(
        "import_issues",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("row", sa.Integer(), nullable=False),
        sa.Column("field", sa.String(length=128), nullable=False),
        sa.Column("value", sa.String(length=2048), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("suggestion", sa.String(length=500), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "job_id"],
            ["import_jobs.org_id", "import_jobs.id"],
            name=op.f("fk_import_issues_org_id_job_id_import_jobs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_import_issues_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_issues")),
    )
    op.create_index(op.f("ix_import_issues_org_id"), "import_issues", ["org_id"], unique=False)
    op.create_index(
        "ix_import_issues_rows", "import_issues", ["org_id", "job_id", "row"], unique=False
    )
    op.create_table(
        "import_rows",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("raw", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("normalized", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("identity_keys", postgresql.ARRAY(sa.String(length=64)), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "job_id"],
            ["import_jobs.org_id", "import_jobs.id"],
            name=op.f("fk_import_rows_org_id_job_id_import_jobs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_import_rows_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_rows")),
        sa.UniqueConstraint("job_id", "row_number", name=op.f("uq_import_rows_job_id_row_number")),
    )
    op.create_index(
        "ix_import_rows_batch",
        "import_rows",
        ["org_id", "job_id", "status", "row_number"],
        unique=False,
    )
    op.create_index(
        "ix_import_rows_keys",
        "import_rows",
        ["identity_keys"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(op.f("ix_import_rows_org_id"), "import_rows", ["org_id"], unique=False)
    op.create_table(
        "orders",
        sa.Column("number", sa.String(length=40), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("manager_id", sa.Uuid(), nullable=True),
        sa.Column("assignee_id", sa.Uuid(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("subtotal", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("discount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("delivery_fee", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("deposit", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("total", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("paid", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("deposit_held", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("payment_status", sa.String(length=16), nullable=False),
        sa.Column("address", sa.String(), nullable=False),
        sa.Column("notes", sa.String(), nullable=False),
        sa.Column("cancel_reason", sa.String(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("priority", sa.String(length=12), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("external_id", sa.String(length=128), nullable=True),
        sa.Column("crm_id", sa.String(length=80), nullable=True),
        sa.Column("possible_duplicate_id", sa.Uuid(), nullable=True),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('new','clarification','confirmed','assigned','preparing','ready','delivering','issued','awaiting_return','returned','completed','cancelled')",
            name="order_status",
        ),
        sa.CheckConstraint("end_date > start_date", name="rental_dates"),
        sa.CheckConstraint(
            "subtotal >= 0 AND discount BETWEEN 0 AND subtotal AND delivery_fee >= 0 AND deposit >= 0 AND total = subtotal + delivery_fee - discount",
            name="order_money",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "assignee_id"],
            ["memberships.org_id", "memberships.id"],
            name=op.f("fk_orders_org_id_assignee_id_memberships"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "customer_id"],
            ["customers.org_id", "customers.id"],
            name=op.f("fk_orders_org_id_customer_id_customers"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "manager_id"],
            ["memberships.org_id", "memberships.id"],
            name=op.f("fk_orders_org_id_manager_id_memberships"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_orders_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["possible_duplicate_id"],
            ["orders.id"],
            name=op.f("fk_orders_possible_duplicate_id_orders"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orders")),
        sa.UniqueConstraint("org_id", "crm_id", name=op.f("uq_orders_org_id_crm_id")),
        sa.UniqueConstraint("org_id", "id", name=op.f("uq_orders_org_id_id")),
        sa.UniqueConstraint("org_id", "number", name=op.f("uq_orders_org_id_number")),
        sa.UniqueConstraint(
            "org_id", "source", "external_id", name=op.f("uq_orders_org_id_source_external_id")
        ),
    )
    op.create_index(
        "ix_order_assignee", "orders", ["org_id", "assignee_id", "status"], unique=False
    )
    op.create_index("ix_order_created", "orders", ["org_id", "created_at"], unique=False)
    op.create_index(
        "ix_order_customer", "orders", ["org_id", "customer_id", "created_at"], unique=False
    )
    op.create_index("ix_order_dates", "orders", ["org_id", "start_date", "end_date"], unique=False)
    op.create_index("ix_order_status", "orders", ["org_id", "status", "deadline"], unique=False)
    op.create_index(op.f("ix_orders_fingerprint"), "orders", ["fingerprint"], unique=False)
    op.create_index(op.f("ix_orders_org_id"), "orders", ["org_id"], unique=False)
    op.create_table(
        "crm_deals",
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=False),
        sa.Column("external_id", sa.String(length=80), nullable=False),
        sa.Column("number", sa.String(length=64), nullable=False),
        sa.Column("stage", sa.String(length=80), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("comments", sa.String(), nullable=False),
        sa.Column("responsible_id", sa.Integer(), nullable=True),
        sa.Column("fields", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "contact_id"],
            ["crm_contacts.org_id", "crm_contacts.id"],
            name=op.f("fk_crm_deals_org_id_contact_id_crm_contacts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "order_id"],
            ["orders.org_id", "orders.id"],
            name=op.f("fk_crm_deals_org_id_order_id_orders"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_crm_deals_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_crm_deals")),
        sa.UniqueConstraint(
            "org_id",
            "provider",
            "external_id",
            name=op.f("uq_crm_deals_org_id_provider_external_id"),
        ),
        sa.UniqueConstraint(
            "org_id", "provider", "order_id", name=op.f("uq_crm_deals_org_id_provider_order_id")
        ),
    )
    op.create_index(op.f("ix_crm_deals_org_id"), "crm_deals", ["org_id"], unique=False)
    op.create_index("ix_crm_deals_org_updated", "crm_deals", ["org_id", "updated_at"], unique=False)
    op.create_table(
        "inventory_movements",
        sa.Column("equipment_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "equipment_id"],
            ["equipment.org_id", "equipment.id"],
            name=op.f("fk_inventory_movements_org_id_equipment_id_equipment"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "order_id"],
            ["orders.org_id", "orders.id"],
            name=op.f("fk_inventory_movements_org_id_order_id_orders"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_inventory_movements_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inventory_movements")),
    )
    op.create_index(
        op.f("ix_inventory_movements_equipment_id"),
        "inventory_movements",
        ["equipment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_inventory_movements_org_id"), "inventory_movements", ["org_id"], unique=False
    )
    op.create_table(
        "leads",
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("external_id", sa.String(length=120), nullable=True),
        sa.Column("customer_id", sa.Uuid(), nullable=True),
        sa.Column("manager_id", sa.Uuid(), nullable=True),
        sa.Column("message", sa.String(length=4000), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("draft_reply", sa.String(length=4000), nullable=False),
        sa.Column("warning", sa.String(length=500), nullable=True),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(status = 'review' AND order_id IS NULL) OR (status = 'converted' AND order_id IS NOT NULL)",
            name="lead_conversion",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "customer_id"],
            ["customers.org_id", "customers.id"],
            name=op.f("fk_leads_org_id_customer_id_customers"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "manager_id"],
            ["memberships.org_id", "memberships.id"],
            name=op.f("fk_leads_org_id_manager_id_memberships"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "order_id"],
            ["orders.org_id", "orders.id"],
            name=op.f("fk_leads_org_id_order_id_orders"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_leads_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_leads")),
        sa.UniqueConstraint("org_id", "id", name=op.f("uq_leads_org_id_id")),
        sa.UniqueConstraint("org_id", "order_id", name=op.f("uq_leads_org_id_order_id")),
        sa.UniqueConstraint(
            "org_id", "source", "external_id", name=op.f("uq_leads_org_id_source_external_id")
        ),
    )
    op.create_index("ix_leads_org_created", "leads", ["org_id", "created_at"], unique=False)
    op.create_index("ix_leads_org_customer", "leads", ["org_id", "customer_id"], unique=False)
    op.create_index(op.f("ix_leads_org_id"), "leads", ["org_id"], unique=False)
    op.create_index(
        "ix_leads_org_status_created", "leads", ["org_id", "status", "created_at"], unique=False
    )
    op.create_table(
        "order_items",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("equipment_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("daily_rate", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("weekly_rate", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("total", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("deposit", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "quantity > 0 AND daily_rate >= 0 AND weekly_rate >= 0 AND unit_price >= 0 AND total=quantity*unit_price AND deposit >= 0",
            name="line_value",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "equipment_id"],
            ["equipment.org_id", "equipment.id"],
            name=op.f("fk_order_items_org_id_equipment_id_equipment"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "order_id"],
            ["orders.org_id", "orders.id"],
            name=op.f("fk_order_items_org_id_order_id_orders"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_order_items_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_items")),
        sa.UniqueConstraint(
            "order_id", "equipment_id", name=op.f("uq_order_items_order_id_equipment_id")
        ),
    )
    op.create_index(op.f("ix_order_items_org_id"), "order_items", ["org_id"], unique=False)
    op.create_table(
        "order_status_history",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("actor_name", sa.String(length=150), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("reason", sa.String(), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "order_id"],
            ["orders.org_id", "orders.id"],
            name=op.f("fk_order_status_history_org_id_order_id_orders"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_order_status_history_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_status_history")),
    )
    op.create_index(
        op.f("ix_order_status_history_order_id"), "order_status_history", ["order_id"], unique=False
    )
    op.create_index(
        op.f("ix_order_status_history_org_id"), "order_status_history", ["org_id"], unique=False
    )
    op.create_table(
        "payments",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("voided", sa.Boolean(), nullable=False),
        sa.Column("note", sa.String(), nullable=False),
        sa.Column("void_reason", sa.String(), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "amount > 0 AND kind IN ('payment','refund','deposit','deposit_return')",
            name="payment_value",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "order_id"],
            ["orders.org_id", "orders.id"],
            name=op.f("fk_payments_org_id_order_id_orders"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_payments_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
    )
    op.create_index(op.f("ix_payments_order_id"), "payments", ["order_id"], unique=False)
    op.create_index(op.f("ix_payments_org_id"), "payments", ["org_id"], unique=False)
    op.create_index("ix_payments_period", "payments", ["org_id", "created_at"], unique=False)
    op.create_table(
        "reservations",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("equipment_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("returned", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('reserved','issued','returned','cancelled')", name="reservation_status"
        ),
        sa.CheckConstraint(
            "quantity>0 AND returned BETWEEN 0 AND quantity AND end_date > start_date",
            name="physical_rental",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "equipment_id"],
            ["equipment.org_id", "equipment.id"],
            name=op.f("fk_reservations_org_id_equipment_id_equipment"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "order_id"],
            ["orders.org_id", "orders.id"],
            name=op.f("fk_reservations_org_id_order_id_orders"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_reservations_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reservations")),
        sa.UniqueConstraint(
            "order_id", "equipment_id", name=op.f("uq_reservations_order_id_equipment_id")
        ),
    )
    op.create_index(op.f("ix_reservations_org_id"), "reservations", ["org_id"], unique=False)
    op.create_index(
        "ix_stock_period",
        "reservations",
        ["org_id", "equipment_id", "status", "start_date", "end_date"],
        unique=False,
    )
    op.create_table(
        "sync_jobs",
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("member_id", sa.Uuid(), nullable=True),
        sa.Column("event_key", sa.String(length=160), nullable=False),
        sa.Column("direction", sa.String(length=20), nullable=False),
        sa.Column("number", sa.String(length=64), nullable=True),
        sa.Column("external_id", sa.String(length=80), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("direction in ('inbound','outbound')", name="sync_job_direction"),
        sa.CheckConstraint(
            "status in ('queued','processing','completed','failed')", name="sync_job_status"
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "member_id"],
            ["memberships.org_id", "memberships.id"],
            name=op.f("fk_sync_jobs_org_id_member_id_memberships"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "order_id"],
            ["orders.org_id", "orders.id"],
            name=op.f("fk_sync_jobs_org_id_order_id_orders"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_sync_jobs_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sync_jobs")),
        sa.UniqueConstraint("org_id", "event_key", name=op.f("uq_sync_jobs_org_id_event_key")),
    )
    op.create_index(op.f("ix_sync_jobs_org_id"), "sync_jobs", ["org_id"], unique=False)
    op.create_index("ix_sync_jobs_org_order", "sync_jobs", ["org_id", "order_id"], unique=False)
    op.create_index(
        "ix_sync_jobs_org_status_created",
        "sync_jobs",
        ["org_id", "status", "created_at"],
        unique=False,
    )
    op.create_table(
        "tasks",
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("assignee_id", sa.Uuid(), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("priority", sa.String(length=12), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("checklist", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("rework", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('new','accepted','in_progress','review','done','rework','cancelled')",
            name="task_status",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "assignee_id"],
            ["memberships.org_id", "memberships.id"],
            name=op.f("fk_tasks_org_id_assignee_id_memberships"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "order_id"],
            ["orders.org_id", "orders.id"],
            name=op.f("fk_tasks_org_id_order_id_orders"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_tasks_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tasks")),
    )
    op.create_index(
        "ix_task_assignee", "tasks", ["org_id", "assignee_id", "status", "deadline"], unique=False
    )
    op.create_index(op.f("ix_tasks_order_id"), "tasks", ["order_id"], unique=False)
    op.create_index(op.f("ix_tasks_org_id"), "tasks", ["org_id"], unique=False)
    op.create_table(
        "ai_extractions",
        sa.Column("lead_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id", "lead_id"],
            ["leads.org_id", "leads.id"],
            name=op.f("fk_ai_extractions_org_id_lead_id_leads"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_ai_extractions_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_extractions")),
        sa.UniqueConstraint("org_id", "lead_id", name=op.f("uq_ai_extractions_org_id_lead_id")),
    )
    op.create_index(op.f("ix_ai_extractions_org_id"), "ai_extractions", ["org_id"], unique=False)

    op.create_foreign_key(
        "fk_membership_customer",
        "memberships",
        "customers",
        ["org_id", "customer_id"],
        ["org_id", "id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_membership_customer", "memberships", type_="foreignkey")
    op.drop_index(op.f("ix_ai_extractions_org_id"), table_name="ai_extractions")
    op.drop_table("ai_extractions")
    op.drop_index(op.f("ix_tasks_org_id"), table_name="tasks")
    op.drop_index(op.f("ix_tasks_order_id"), table_name="tasks")
    op.drop_index("ix_task_assignee", table_name="tasks")
    op.drop_table("tasks")
    op.drop_index("ix_sync_jobs_org_status_created", table_name="sync_jobs")
    op.drop_index("ix_sync_jobs_org_order", table_name="sync_jobs")
    op.drop_index(op.f("ix_sync_jobs_org_id"), table_name="sync_jobs")
    op.drop_table("sync_jobs")
    op.drop_index("ix_stock_period", table_name="reservations")
    op.drop_index(op.f("ix_reservations_org_id"), table_name="reservations")
    op.drop_table("reservations")
    op.drop_index("ix_payments_period", table_name="payments")
    op.drop_index(op.f("ix_payments_org_id"), table_name="payments")
    op.drop_index(op.f("ix_payments_order_id"), table_name="payments")
    op.drop_table("payments")
    op.drop_index(op.f("ix_order_status_history_org_id"), table_name="order_status_history")
    op.drop_index(op.f("ix_order_status_history_order_id"), table_name="order_status_history")
    op.drop_table("order_status_history")
    op.drop_index(op.f("ix_order_items_org_id"), table_name="order_items")
    op.drop_table("order_items")
    op.drop_index("ix_leads_org_status_created", table_name="leads")
    op.drop_index(op.f("ix_leads_org_id"), table_name="leads")
    op.drop_index("ix_leads_org_customer", table_name="leads")
    op.drop_index("ix_leads_org_created", table_name="leads")
    op.drop_table("leads")
    op.drop_index(op.f("ix_inventory_movements_org_id"), table_name="inventory_movements")
    op.drop_index(op.f("ix_inventory_movements_equipment_id"), table_name="inventory_movements")
    op.drop_table("inventory_movements")
    op.drop_index("ix_crm_deals_org_updated", table_name="crm_deals")
    op.drop_index(op.f("ix_crm_deals_org_id"), table_name="crm_deals")
    op.drop_table("crm_deals")
    op.drop_index(op.f("ix_orders_org_id"), table_name="orders")
    op.drop_index(op.f("ix_orders_fingerprint"), table_name="orders")
    op.drop_index("ix_order_status", table_name="orders")
    op.drop_index("ix_order_dates", table_name="orders")
    op.drop_index("ix_order_customer", table_name="orders")
    op.drop_index("ix_order_created", table_name="orders")
    op.drop_index("ix_order_assignee", table_name="orders")
    op.drop_table("orders")
    op.drop_index(op.f("ix_import_rows_org_id"), table_name="import_rows")
    op.drop_index("ix_import_rows_keys", table_name="import_rows", postgresql_using="gin")
    op.drop_index("ix_import_rows_batch", table_name="import_rows")
    op.drop_table("import_rows")
    op.drop_index("ix_import_issues_rows", table_name="import_issues")
    op.drop_index(op.f("ix_import_issues_org_id"), table_name="import_issues")
    op.drop_table("import_issues")
    op.drop_index(op.f("ix_crm_contacts_org_id"), table_name="crm_contacts")
    op.drop_table("crm_contacts")
    op.drop_index(op.f("ix_sessions_org_id"), table_name="sessions")
    op.drop_index(op.f("ix_sessions_member_id"), table_name="sessions")
    op.drop_index(op.f("ix_sessions_expires_at"), table_name="sessions")
    op.drop_table("sessions")
    op.drop_index(op.f("ix_notifications_org_id"), table_name="notifications")
    op.drop_index("ix_member_alerts", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index(op.f("ix_invitations_org_id"), table_name="invitations")
    op.drop_table("invitations")
    op.drop_index("ix_import_jobs_org_status_time", table_name="import_jobs")
    op.drop_index(op.f("ix_import_jobs_org_id"), table_name="import_jobs")
    op.drop_table("import_jobs")
    op.drop_index(op.f("ix_equipment_org_id"), table_name="equipment")
    op.drop_index(op.f("ix_equipment_category_id"), table_name="equipment")
    op.drop_table("equipment")
    op.drop_index(op.f("ix_customers_org_id"), table_name="customers")
    op.drop_index("ix_customer_phone", table_name="customers")
    op.drop_index("ix_customer_email", table_name="customers")
    op.drop_index("ix_customer_activity", table_name="customers")
    op.drop_table("customers")
    op.drop_index("ix_audit_subject", table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_org_id"), table_name="audit_logs")
    op.drop_index("ix_audit_date", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index(op.f("ix_telegram_receipts_org_id"), table_name="telegram_receipts")
    op.drop_table("telegram_receipts")
    op.drop_index("ix_pending_events", table_name="outbox_events")
    op.drop_index(op.f("ix_outbox_events_org_id"), table_name="outbox_events")
    op.drop_table("outbox_events")
    op.drop_index(op.f("ix_order_counters_org_id"), table_name="order_counters")
    op.drop_table("order_counters")
    op.drop_index(op.f("ix_memberships_user_id"), table_name="memberships")
    op.drop_index(op.f("ix_memberships_org_id"), table_name="memberships")
    op.drop_table("memberships")
    op.drop_index(op.f("ix_login_attempts_user_id"), table_name="login_attempts")
    op.drop_table("login_attempts")
    op.drop_index(op.f("ix_import_templates_org_id"), table_name="import_templates")
    op.drop_table("import_templates")
    op.drop_index(op.f("ix_idempotency_keys_org_id"), table_name="idempotency_keys")
    op.drop_table("idempotency_keys")
    op.drop_index(op.f("ix_crm_connections_org_id"), table_name="crm_connections")
    op.drop_table("crm_connections")
    op.drop_index(op.f("ix_comments_org_id"), table_name="comments")
    op.drop_index("ix_comment_target", table_name="comments")
    op.drop_table("comments")
    op.drop_index(op.f("ix_categories_org_id"), table_name="categories")
    op.drop_table("categories")
    op.drop_index(op.f("ix_attachments_org_id"), table_name="attachments")
    op.drop_index("ix_attachment_target", table_name="attachments")
    op.drop_table("attachments")
    op.drop_index(op.f("ix_ai_usage_org_id"), table_name="ai_usage")
    op.drop_table("ai_usage")
    op.drop_table("users")
    op.drop_table("organizations")
