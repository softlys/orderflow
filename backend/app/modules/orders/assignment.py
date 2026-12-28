from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import FIELD, Actor, active_member
from app.core.errors import check_version, conflict
from app.core.events import audit
from app.db.base import utcnow
from app.db.models import Category, Equipment, Membership, Order, OrderItem, Task, User
from app.modules.orders.events import changed
from app.modules.orders.policy import get_order
from app.modules.tasks.schemas import TaskInput
from app.modules.tasks.service import TASK_CLOSED, save_task


def on_shift(member: Membership, local: datetime) -> bool:
    schedule = member.schedule
    return (
        member.available
        and local.weekday() in schedule["days"]
        and schedule["start"] <= local.strftime("%H:%M") < schedule["end"]
    )


def score(
    member: Membership, load: int, priority: str, categories: set[str], delivery: bool
) -> int:
    role = member.role
    match = bool(set(member.specializations) & categories)
    fit = (delivery and role == "courier") or (not delivery and role == "warehouse")
    # Urgent jobs favour immediate capacity over a specialist with a long queue.
    weight = {"urgent": 12, "high": 7, "normal": 4, "low": 2}[priority]
    return (10 if match else 0) + (5 if fit else 0) - load * weight


async def choose(db: AsyncSession, actor: Actor, order: Order) -> tuple[UUID | None, str]:
    local = utcnow().astimezone(ZoneInfo(actor.org.timezone))
    candidates = list(
        await db.scalars(
            select(Membership)
            .join(User)
            .where(
                Membership.org_id == actor.org_id,
                Membership.active,
                User.active,
                Membership.available,
                Membership.role.in_(FIELD),
            )
            .order_by(Membership.id)
            .with_for_update(of=Membership)
        )
    )
    candidates = [m for m in candidates if on_shift(m, local)]
    if not candidates:
        return None, "На смене нет доступных исполнителей"
    categories = set(
        await db.scalars(
            select(Category.name)
            .join(Equipment, Equipment.category_id == Category.id)
            .join(OrderItem, OrderItem.equipment_id == Equipment.id)
            .where(
                Category.org_id == actor.org_id,
                Equipment.org_id == actor.org_id,
                OrderItem.org_id == actor.org_id,
                OrderItem.order_id == order.id,
            )
        )
    )
    loads = {
        mid: count
        for mid, count in await db.execute(
            select(Task.assignee_id, func.count())
            .where(Task.org_id == actor.org_id, Task.status.not_in(TASK_CLOSED))
            .group_by(Task.assignee_id)
        )
    }
    person = max(
        candidates,
        key=lambda m: score(m, loads.get(m.id, 0), order.priority, categories, bool(order.address)),
    )
    special = ", ".join(sorted(set(person.specializations) & categories)) or "общий профиль"
    explanation = (
        f"На смене · {person.role} · {special} · активных задач {loads.get(person.id, 0)} · "
        f"приоритет {order.priority} · кандидатов {len(candidates)}"
    )
    return person.id, explanation


async def assign(
    db: AsyncSession, actor: Actor, order_id: UUID, version: int, assignee_id: UUID | None = None
) -> Order:
    actor.require("orders.write")
    row = await get_order(db, actor, order_id, lock=True)
    check_version(row.version, version)
    if row.status not in {"confirmed", "assigned"}:
        raise conflict("Сначала подтвердите заказ")
    if assignee_id:
        await active_member(db, actor.org_id, assignee_id)
        explanation = "Назначено вручную"
    else:
        assignee_id, explanation = await choose(db, actor, row)
    if not assignee_id:
        await audit(db, actor, "order.unassigned", "order", row.id, {"reason": explanation})
        return row
    if assignee_id == row.assignee_id:
        return row
    title = f"Подготовить заказ {row.number}"
    if row.assignee_id:
        previous = await db.scalar(
            select(Task)
            .where(
                Task.org_id == row.org_id,
                Task.order_id == row.id,
                Task.assignee_id == row.assignee_id,
                Task.title == title,
                Task.status.not_in(TASK_CLOSED),
            )
            .with_for_update()
        )
        if previous:
            previous.status = "cancelled"
            previous.version += 1
            await audit(
                db, actor, "task.cancelled", "task", previous.id, {"reason": "Переназначение"}
            )
    row.status = "assigned"
    row.assignee_id = assignee_id
    row.version += 1
    await db.flush()
    await save_task(
        db,
        actor,
        TaskInput.model_validate(
            dict(
                title=title,
                order_id=row.id,
                assignee_id=assignee_id,
                priority=row.priority,
                deadline=row.deadline,
            )
        ),
    )
    await changed(db, actor, row, "order.assigned", explanation, history=True)
    return row
