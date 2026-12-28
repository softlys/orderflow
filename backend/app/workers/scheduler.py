"""Periodic, idempotent deadline reminders, escalation and organization-local daily digests."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from time import perf_counter
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import case, delete, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import LEADERS, MANAGERS
from app.core.events import notify
from app.core.observability import log
from app.db.base import utcnow
from app.db.models import Membership, Notification, Order, Organization, Payment, Task, User
from app.db.query import utc_bounds
from app.db.session import Session
from app.modules.imports.models import ImportJob
from app.modules.orders.policy import CLOSED, OUT
from app.modules.tasks.service import TASK_CLOSED

from .runtime import serve


@dataclass(frozen=True)
class Reminder:
    kind: str
    title: str
    body: str
    key: str
    link: str


async def _digest(db: AsyncSession, org: Organization, now: datetime) -> Reminder:
    today = now.astimezone(ZoneInfo(org.timezone)).date()
    start, end = utc_bounds(today, today, org.timezone)
    active = Order.status.not_in(CLOSED)
    created, running, overdue = (
        await db.execute(
            select(
                func.count().filter(Order.created_at >= start, Order.created_at < end),
                func.count().filter(active),
                func.count().filter(active, Order.deadline < now),
            )
            .select_from(Order)
            .where(Order.org_id == org.id)
        )
    ).one()
    cash = await db.scalar(
        select(
            func.sum(
                case(
                    (Payment.kind == "payment", Payment.amount),
                    else_=-Payment.amount,
                )
            )
        ).where(
            Payment.org_id == org.id,
            Payment.created_at >= start,
            Payment.created_at < end,
            Payment.kind.in_(("payment", "refund")),
            Payment.voided.is_(False),
        )
    )
    return Reminder(
        "digest",
        f"Сводка за {today:%d.%m.%Y}",
        f"Новых заказов {created}, активных {running}, просрочено {overdue}. "
        f"Получено за вычетом возвратов {cash or 0:.2f} {org.currency}.",
        f"digest:{today.isoformat()}",
        "/analytics",
    )


async def _send(
    db: AsyncSession,
    org_id: UUID,
    reminders: list[tuple[UUID, Reminder]],
) -> int:
    if not reminders:
        return 0
    # Avoid per-recipient SQL on repeated scans. notify() additionally guards against races.
    keys = list({message.key for _, message in reminders})
    known: set[tuple[UUID, str]] = set()
    for start in range(0, len(keys), 1000):
        known.update(
            (member_id, key)
            for member_id, key in await db.execute(
                select(Notification.member_id, Notification.key).where(
                    Notification.org_id == org_id, Notification.key.in_(keys[start : start + 1000])
                )
            )
        )
    count = 0
    for member_id, message in reminders:
        if (member_id, message.key) in known:
            continue
        await notify(
            db,
            org_id,
            member_id,
            message.kind,
            message.title,
            message.body,
            message.key,
            message.link,
        )
        known.add((member_id, message.key))
        count += 1
    return count


async def schedule_org(db: AsyncSession, org: Organization, now: datetime) -> int:
    locked = await db.scalar(
        text("SELECT pg_try_advisory_xact_lock(hashtextextended(:k,0))"),
        {"k": f"orderflow:scheduler:{org.id}"},
    )
    if not locked:
        return 0
    zone = ZoneInfo(org.timezone)
    local = now.astimezone(zone)
    soon = now + timedelta(minutes=org.reminder_minutes)
    team = list(
        await db.scalars(
            select(Membership)
            .join(User, User.id == Membership.user_id)
            .where(Membership.org_id == org.id, Membership.active, User.active)
        )
    )
    active = {m.id for m in team}
    managers = {m.id for m in team if m.role in MANAGERS}
    leaders = {m.id for m in team if m.role in LEADERS}
    customers = {m.customer_id: m.id for m in team if m.customer_id and m.role == "customer"}
    reminders: list[tuple[UUID, Reminder]] = []

    def queue(message: Reminder, recipients: set[UUID]) -> None:
        reminders.extend((uid, message) for uid in sorted(recipients & active))

    orders = await db.scalars(
        select(Order).where(
            Order.org_id == org.id,
            Order.status.not_in(CLOSED),
            or_(
                Order.deadline <= soon,
                Order.status.in_(OUT) & (Order.end_date <= soon.astimezone(zone).date()),
            ),
        )
    )
    for order in orders:
        recipients = {uid for uid in (order.manager_id, order.assignee_id) if uid and uid in active}
        if not recipients:
            recipients = managers.copy()
        if order.deadline and order.deadline <= soon:
            late = order.deadline < now
            kind = "order.overdue" if late else "order.due"
            queue(
                Reminder(
                    kind,
                    "Заказ просрочен" if late else "Приближается срок заказа",
                    f"{order.number} · {order.deadline.astimezone(zone):%d.%m.%Y %H:%M}",
                    f"{kind}:{order.id}:{order.deadline.timestamp():.0f}",
                    f"/orders/{order.id}",
                ),
                recipients | leaders if late else recipients,
            )
        if order.status in OUT and order.end_date <= soon.astimezone(zone).date():
            customer = customers.get(order.customer_id)
            if customer:
                recipients.add(customer)
            late = order.end_date < local.date()
            kind = "rental.overdue" if late else "rental.return_due"
            queue(
                Reminder(
                    kind,
                    "Возврат просрочен" if late else "Пора вернуть оборудование",
                    f"{order.number} · дата возврата {order.end_date:%d.%m.%Y}",
                    f"{kind}:{order.id}:{order.end_date}",
                    f"/orders/{order.id}",
                ),
                recipients | leaders if late else recipients,
            )

    tasks = await db.scalars(
        select(Task).where(
            Task.org_id == org.id,
            Task.status.not_in(TASK_CLOSED),
            Task.deadline <= soon,
        )
    )
    for task in tasks:
        if not task.deadline:
            continue
        late = task.deadline < now
        kind = "task.overdue" if late else "task.due"
        queue(
            Reminder(
                kind,
                "Задача просрочена" if late else "Приближается срок задачи",
                f"{task.title} · {task.deadline.astimezone(zone):%d.%m.%Y %H:%M}",
                f"{kind}:{task.id}:{task.deadline.timestamp():.0f}",
                f"/tasks/{task.id}",
            ),
            {task.assignee_id} | leaders if late else {task.assignee_id},
        )

    if local.hour >= 18:
        subscribers = {m.id for m in team if m.id in managers and m.preferences.get("digest", True)}
        if subscribers:
            queue(await _digest(db, org, now), subscribers)
    await db.execute(
        delete(ImportJob).where(
            ImportJob.org_id == org.id,
            ImportJob.status == "preview",
            ImportJob.created_at < now - timedelta(days=1),
        )
    )
    return await _send(db, org.id, reminders)


async def run_once(now: datetime | None = None, *, org_id: UUID | None = None) -> int:
    current = now or utcnow()
    if current.tzinfo is None:
        raise ValueError("An aware UTC timestamp is required")
    async with Session() as db:
        query = select(Organization.id).order_by(Organization.id)
        if org_id is not None:
            query = query.where(Organization.id == org_id)
        ids = list(await db.scalars(query))
    total = 0
    failed = 0
    for tenant in ids:
        started = perf_counter()
        try:
            async with Session.begin() as db:
                org = await db.get(Organization, tenant)
                if org:
                    count = await schedule_org(db, org, current)
                    total += count
                    log(
                        "scheduler.tick",
                        service="scheduler",
                        org_id=tenant,
                        notifications=count,
                        duration_ms=round((perf_counter() - started) * 1000, 1),
                    )
        except Exception as exc:
            failed += 1
            log(
                "scheduler.error",
                service="scheduler",
                org_id=tenant,
                level=logging.ERROR,
                error=type(exc).__name__,
            )
    if failed:
        raise RuntimeError(f"Periodic work failed in {failed} organizations")
    return total


if __name__ == "__main__":
    asyncio.run(serve("scheduler", run_once, 60.0))
