from collections.abc import Mapping
from typing import Final
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import MANAGERS, Actor
from app.core.errors import missing
from app.db.models import Order

CLOSED: Final = frozenset({"cancelled", "completed"})
OUT: Final = frozenset({"issued", "awaiting_return"})
TRANSITIONS: Final[Mapping[str, tuple[str, ...]]] = {
    "new": ("clarification", "confirmed", "cancelled"),
    "clarification": ("new", "confirmed", "cancelled"),
    "confirmed": ("assigned", "cancelled"),
    "assigned": ("preparing", "cancelled"),
    "preparing": ("ready", "cancelled"),
    "ready": ("delivering", "issued", "cancelled"),
    "delivering": ("issued", "ready"),
    "issued": ("awaiting_return", "returned"),
    "awaiting_return": ("returned",),
    "returned": ("completed",),
    "completed": (),
    "cancelled": (),
}


def transitions(actor: Actor, row: Order) -> list[str]:
    options = list(TRANSITIONS[row.status])
    if actor.role in MANAGERS:
        if not row.assignee_id and "assigned" in options:
            options.remove("assigned")
        if row.possible_duplicate_id and "confirmed" in options:
            options.remove("confirmed")
        return options
    if actor.role == "customer":
        if actor.customer_id == row.customer_id and (
            row.status in ("new", "clarification")
            or (row.status == "confirmed" and row.start_date > actor.today)
        ):
            return ["cancelled"]
        return []
    if actor.member_id != row.assignee_id:
        return []
    if actor.role == "courier":
        return [
            s
            for s in options
            if s == "delivering" or (s == "issued" and row.status == "delivering")
        ]
    return [
        s for s in options if s in {"preparing", "ready", "issued", "awaiting_return", "returned"}
    ]


def visible(actor: Actor) -> Select[Order]:
    actor.require("orders.read")
    stmt = select(Order).where(Order.org_id == actor.org_id)
    if actor.role == "customer":
        stmt = stmt.where(Order.customer_id == actor.customer_id)
    elif actor.role not in MANAGERS:
        stmt = stmt.where(Order.assignee_id == actor.member_id)
    return stmt


async def get_order(db: AsyncSession, actor: Actor, order_id: UUID, *, lock: bool = False) -> Order:
    stmt = visible(actor).where(Order.id == order_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    order = await db.scalar(stmt)
    if not order:
        raise missing()
    return order
