from dataclasses import dataclass
from datetime import date
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import forbidden, missing
from app.db.base import utcnow
from app.db.models import Membership, Organization, User

LEADERS = frozenset({"owner", "administrator"})
MANAGERS = LEADERS | {"manager"}
FIELD = frozenset({"employee", "warehouse", "courier"})
BASE = frozenset({"orders.read", "equipment.read", "profile", "notifications", "telegram"})
STAFF = BASE | {"tasks.read", "tasks.update"}
BUSINESS = STAFF | {
    "customers.write",
    "customers.read",
    "team.read",
    "orders.write",
    "tasks.write",
    "equipment.write",
    "imports",
    "leads",
    "crm",
    "analytics",
    "payments",
}
ADMIN = BUSINESS | {"team", "audit", "settings", "integrations"}
GRANTS = {
    "owner": ADMIN,
    "administrator": ADMIN,
    "manager": BUSINESS,
    "employee": STAFF,
    "warehouse": STAFF | {"equipment.write"},
    "courier": STAFF,
    "customer": BASE,
}


@dataclass(slots=True, frozen=True)
class Actor:
    org_id: UUID
    user_id: UUID
    member_id: UUID
    role: str
    customer_id: UUID | None
    name: str
    org: Organization
    telegram_id: int | None = None

    def can(self, permission: str) -> bool:
        return permission in GRANTS.get(self.role, ()) and self.org.features.get(permission, True)

    def require(self, permission: str) -> None:
        if not self.can(permission):
            raise forbidden()

    @property
    def today(self) -> date:
        return utcnow().astimezone(ZoneInfo(self.org.timezone)).date()


async def get_actor(db: AsyncSession, org_id: UUID, member_id: UUID) -> Actor:
    row = (
        await db.execute(
            select(Membership, User, Organization)
            .join(User, User.id == Membership.user_id)
            .join(Organization, Organization.id == Membership.org_id)
            .where(
                Membership.org_id == org_id,
                Membership.id == member_id,
                Membership.active,
                User.active,
            )
            .execution_options(populate_existing=True)
        )
    ).one_or_none()
    if not row:
        raise forbidden()
    member, user, org = row
    return Actor(
        org.id,
        user.id,
        member.id,
        member.role,
        member.customer_id,
        user.name,
        org,
        member.telegram_id,
    )


async def active_member(
    db: AsyncSession, org_id: UUID, member_id: UUID, roles: frozenset[str] = MANAGERS | FIELD
) -> Membership:
    member = await db.scalar(
        select(Membership)
        .join(User, Membership.user_id == User.id)
        .where(
            Membership.id == member_id,
            Membership.org_id == org_id,
            Membership.active,
            User.active,
            Membership.role.in_(roles),
        )
    )
    if not member:
        raise missing()
    return member
