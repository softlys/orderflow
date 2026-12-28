"""Domain models. External adapters register their own tables in db.registry."""

from app.db.base import Base, Entity, TenantEntity
from app.db.commerce import (
    Category,
    Equipment,
    Movement,
    Order,
    OrderCounter,
    OrderHistory,
    OrderItem,
    Payment,
    Reservation,
    Task,
)
from app.db.identity import (
    Customer,
    Invitation,
    LoginAttempt,
    LoginSession,
    Membership,
    Organization,
    User,
)
from app.db.messaging import (
    Attachment,
    AuditLog,
    Comment,
    IdempotencyKey,
    Notification,
    OutboxEvent,
)

__all__ = [
    "Base",
    "Entity",
    "TenantEntity",
    "Organization",
    "User",
    "Membership",
    "LoginSession",
    "LoginAttempt",
    "Invitation",
    "Customer",
    "Category",
    "Equipment",
    "Order",
    "OrderCounter",
    "OrderItem",
    "OrderHistory",
    "Payment",
    "Reservation",
    "Movement",
    "Task",
    "Attachment",
    "AuditLog",
    "Comment",
    "IdempotencyKey",
    "Notification",
    "OutboxEvent",
]
