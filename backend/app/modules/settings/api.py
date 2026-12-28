from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Query
from pydantic import Field, field_validator
from sqlalchemy import select, update

from app.api.deps import DB, Current
from app.core.config import settings
from app.core.errors import conflict
from app.core.events import audit
from app.core.mail import send_mail
from app.core.schemas import Amount, Data, Filters, Input, Name, WebImage, fields
from app.db.models import Membership, Notification, Order, Organization, User
from app.db.query import ordered, page, search
from app.modules.auth.service import ORG_FIELDS
from app.modules.customers.service import list_customers
from app.modules.inventory.service import list_equipment
from app.modules.orders.views import list_orders
from app.modules.tasks.service import list_tasks

router = APIRouter(tags=["Workspace"])


class OrgEdit(Input):
    name: Name | None = None
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    timezone: str | None = Field(default=None, max_length=80)
    logo_url: WebImage | None = None
    accent: str | None = Field(default=None, pattern="^#[0-9a-fA-F]{6}$")
    auto_assign: bool | None = None
    delivery_fee: Amount | None = None
    reminder_minutes: int | None = Field(default=None, ge=5, le=10080)
    max_rental_days: int | None = Field(default=None, ge=1, le=3650)
    features: dict[Literal["telegram", "leads", "crm", "imports"], bool] | None = None

    @field_validator("timezone")
    @classmethod
    def zone(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError("Некорректный часовой пояс") from exc
        return value


class Preferences(Input):
    web: bool = True
    email: bool = False
    telegram: bool = True
    digest: bool = True


class Read(Input):
    ids: list[UUID] | None = Field(default=None, max_length=500)


@router.get("/organizations/current")
async def organization(actor: Current) -> Data:
    return fields(actor.org, ORG_FIELDS)


@router.patch("/organizations/current")
async def edit(db: DB, actor: Current, data: OrgEdit) -> Data:
    actor.require("settings")
    org = await db.get_one(Organization, actor.org_id, with_for_update=True, populate_existing=True)
    if (
        data.currency
        and data.currency != org.currency
        and await db.scalar(select(Order.id).where(Order.org_id == org.id).limit(1))
    ):
        raise conflict("Валюта зафиксирована после первого заказа")
    changes = data.model_dump(exclude_none=True)
    if "features" in changes:
        changes["features"] = org.features | changes["features"]
    if "logo_url" in data.model_fields_set:
        changes["logo_url"] = data.logo_url
    for key, value in changes.items():
        setattr(org, key, value)
    await audit(
        db, actor, "organization.updated", "organization", actor.org_id, {"fields": sorted(changes)}
    )
    return fields(org, ORG_FIELDS)


@router.get("/settings/notifications")
async def prefs(db: DB, actor: Current) -> Data:
    return (await db.get_one(Membership, actor.member_id)).preferences


@router.put("/settings/notifications")
async def save_preferences(db: DB, actor: Current, data: Preferences) -> Data:
    member = await db.get_one(Membership, actor.member_id)
    member.preferences = data.model_dump()
    await audit(db, actor, "notifications.settings", "membership", member.id)
    return member.preferences


@router.get("/notifications")
async def notifications(db: DB, actor: Current, f: Annotated[Filters, Query()]) -> Data:
    stmt = select(Notification).where(
        Notification.org_id == actor.org_id,
        Notification.member_id == actor.member_id,
        Notification.visible,
    )
    if f.status in {"read", "unread"}:
        stmt = stmt.where(Notification.read == (f.status == "read"))
    if f.q:
        stmt = stmt.where(search(f.q, Notification.title, Notification.body))
    rows, total = await page(db, ordered(stmt, Notification, f, "created_at"), f)
    return f.result([fields(r, "id title body kind link read created_at") for r in rows], total)


@router.post("/notifications/read")
async def mark_read(db: DB, actor: Current, data: Read) -> Data:
    stmt = update(Notification).where(
        Notification.org_id == actor.org_id,
        Notification.member_id == actor.member_id,
        Notification.read.is_(False),
        Notification.visible,
    )
    if data.ids is not None:
        stmt = stmt.where(Notification.id.in_(data.ids))
    ids = list(await db.scalars(stmt.values(read=True).returning(Notification.id)))
    return {"count": len(ids)}


@router.get("/integrations/email")
async def mail_status(actor: Current) -> Data:
    actor.require("integrations")
    return dict(
        configured=bool(settings.smtp_host), mode="smtp" if settings.smtp_host else "disabled"
    )


@router.post("/integrations/email/test")
async def mail_test(db: DB, actor: Current) -> Data:
    actor.require("integrations")
    user = await db.get_one(User, actor.user_id)
    await send_mail(
        user.email, "OrderFlow · проверка SMTP", "Тестовая отправка из настроек организации."
    )
    await audit(db, actor, "smtp.tested", "organization", actor.org_id)
    return {"ok": True, "message": "Письмо отправлено"}


@router.get("/search")
async def global_search(
    db: DB, actor: Current, q: str = Query(min_length=1, max_length=150)
) -> Data:
    f = Filters(q=q, size=5)
    return {
        "orders": (await list_orders(db, actor, f))["items"],
        "customers": (await list_customers(db, actor, f))["items"]
        if actor.can("customers.read")
        else [],
        "tasks": (await list_tasks(db, actor, f))["items"] if actor.can("tasks.read") else [],
        "equipment": (await list_equipment(db, actor, f))["items"],
    }
