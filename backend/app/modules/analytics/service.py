from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.errors import DomainError
from app.core.schemas import Data, Filters
from app.db.base import utcnow
from app.db.models import (
    Category,
    Customer,
    Equipment,
    Order,
    OrderItem,
    Payment,
    Reservation,
    Task,
)
from app.db.query import utc_bounds
from app.modules.employees.service import team
from app.modules.leads.models import Lead
from app.modules.orders.policy import CLOSED
from app.modules.orders.pricing import money
from app.modules.orders.views import query, summaries

ZERO = Decimal("0.00")


def percent(part: int, total: int) -> float:
    return round(part * 100 / total, 1) if total else 0.0


def distribution(counter: Counter[str]) -> list[Data]:
    return [{"name": name, "count": count} for name, count in counter.most_common()]


async def period_report(
    db: AsyncSession, actor: Actor, start: date, end: date, f: Filters, *, details: bool
) -> Data:
    org = actor.org_id
    zone = ZoneInfo(actor.org.timezone)
    after, before = utc_bounds(start, end, actor.org.timezone)
    days = (end - start).days + 1
    # Orders use creation time. Money uses the posting time even for earlier orders.
    order_query = query(actor, f.model_copy(update={"start": None, "end": None})).order_by(None)
    ids = order_query.with_only_columns(Order.id)
    cohort = order_query.where(Order.created_at >= after, Order.created_at < before)
    rows = list(await db.scalars(cohort.order_by(Order.created_at.desc())))
    statuses = Counter(r.status for r in rows)
    sources = Counter(r.source for r in rows)
    dates = Counter(r.created_at.astimezone(zone).date() for r in rows)
    billable = [r for r in rows if r.status != "cancelled"]
    now = utcnow()
    late = sum(1 for r in rows if r.status not in CLOSED and r.deadline and r.deadline < now)
    total = sum((r.total for r in billable), ZERO)
    confirmed = sum((r.total for r in billable if r.status not in {"new", "clarification"}), ZERO)
    hours = [(r.completed_at - r.created_at).total_seconds() / 3600 for r in rows if r.completed_at]
    revenue: dict[date, Decimal] = defaultdict(lambda: ZERO)
    deposits = ZERO
    payments = select(Payment.created_at, Payment.kind, Payment.amount).where(
        Payment.org_id == org,
        Payment.order_id.in_(ids),
        Payment.voided.is_(False),
        Payment.created_at >= after,
        Payment.created_at < before,
    )
    for timestamp, kind, amount in await db.execute(payments):
        if kind in {"deposit", "deposit_return"}:
            deposits += amount if kind == "deposit" else -amount
        else:
            revenue[timestamp.astimezone(zone).date()] += amount if kind == "payment" else -amount
    new_clients = (
        select(func.count())
        .select_from(Customer)
        .where(
            Customer.org_id == org,
            Customer.created_at >= after,
            Customer.created_at < before,
            Customer.merged_into.is_(None),
        )
    )
    if f.source:
        new_clients = new_clients.where(Customer.source == f.source)
    if f.assignee_id or f.status or f.category_id:
        new_clients = new_clients.where(
            Customer.id.in_(cohort.with_only_columns(Order.customer_id))
        )
    repeats = (
        select(Order.customer_id)
        .where(
            Order.org_id == org,
            Order.status != "cancelled",
            Order.created_at < before,
            Order.customer_id.in_(
                cohort.with_only_columns(Order.customer_id).where(Order.status != "cancelled")
            ),
        )
        .group_by(Order.customer_id)
        .having(func.count() > 1)
    )
    leads_stmt = select(func.count(), func.count(Lead.order_id)).where(
        Lead.org_id == org, Lead.created_at >= after, Lead.created_at < before
    )
    if f.source:
        leads_stmt = leads_stmt.where(Lead.source == f.source)
    if f.assignee_id or f.status or f.category_id:
        leads_stmt = leads_stmt.where(Lead.order_id.in_(ids))
    leads, converted = (await db.execute(leads_stmt)).one()
    tasks = select(func.count(), func.count().filter(Task.completed_at <= Task.deadline)).where(
        Task.org_id == org,
        Task.status == "done",
        Task.deadline.is_not(None),
        Task.created_at >= after,
        Task.created_at < before,
    )
    if f.assignee_id:
        tasks = tasks.where(Task.assignee_id == f.assignee_id)
    if f.status or f.category_id or f.source:
        tasks = tasks.where(Task.order_id.in_(ids))
    finished, on_time = (await db.execute(tasks)).one()
    inventory = (
        select(Equipment.id, Equipment.name, Equipment.quantity, Category.name)
        .join(Category, Category.id == Equipment.category_id)
        .where(Equipment.org_id == org, Category.org_id == org)
    )
    if f.category_id:
        inventory = inventory.where(Equipment.category_id == f.category_id)
    products = {key: (name, qty, cat) for key, name, qty, cat in await db.execute(inventory)}
    used: Counter[UUID] = Counter()
    for key, pickup, due, qty, returned in await db.execute(
        select(
            Reservation.equipment_id,
            Reservation.start_date,
            Reservation.end_date,
            Reservation.quantity,
            Reservation.returned_at,
        ).where(
            Reservation.org_id == org,
            Reservation.order_id.in_(ids),
            Reservation.status != "cancelled",
            Reservation.start_date <= end,
            Reservation.end_date > start,
        )
    ):
        if key in products:
            if returned:
                due = min(
                    due,
                    max(
                        pickup + timedelta(days=1),
                        returned.astimezone(zone).date() + timedelta(days=1),
                    ),
                )
            overlap = (min(end + timedelta(days=1), due) - max(start, pickup)).days
            used[key] += qty * max(0, overlap)
    capacity = sum(x[1] for x in products.values()) * days
    result: Data = {
        "metrics": dict(
            orders=len(rows),
            new=statuses["new"],
            active=sum(r.status not in CLOSED for r in rows),
            completed=statuses["completed"],
            cancelled=statuses["cancelled"],
            overdue=late,
            total=total,
            confirmed=confirmed,
            average=money(total / len(billable)) if billable else ZERO,
            revenue=sum(revenue.values(), ZERO),
            deposits=deposits,
            new_customers=await db.scalar(new_clients),
            repeat_customers=await db.scalar(select(func.count()).select_from(repeats.subquery())),
            leads=leads,
            converted=converted,
            conversion=percent(converted, leads),
            overdue_pct=percent(late, len(rows)),
            avg_hours=round(sum(hours) / len(hours), 1) if hours else 0.0,
            on_time_pct=percent(on_time, finished),
            utilization=percent(sum(used.values()), capacity),
        )
    }
    if details:
        popular: Counter[UUID] = Counter()
        categories: Counter[str] = Counter()
        for key, count in await db.execute(
            select(OrderItem.equipment_id, func.sum(OrderItem.quantity))
            .where(
                OrderItem.org_id == org,
                OrderItem.order_id.in_(
                    cohort.with_only_columns(Order.id).where(Order.status != "cancelled")
                ),
            )
            .group_by(OrderItem.equipment_id)
        ):
            if key in products:
                popular[key] = count
                categories[products[key][2]] += count
        equipment = [
            {
                "id": key,
                "name": products[key][0],
                "count": n,
                "utilization": percent(used[key], products[key][1] * days),
            }
            for key, n in popular.most_common()
        ]
        people = await team(
            db, actor, Filters(), member_id=f.assignee_id, period=(after, before), limit=False
        )
        series = []
        for i in range(days):
            day = start + timedelta(days=i)
            series.append({"date": day, "orders": dates[day], "revenue": revenue[day]})
        result.update(
            statuses=distribution(statuses),
            sources=distribution(sources),
            categories=distribution(categories),
            equipment=equipment,
            series=series,
            employees=people["items"],
            recent=await summaries(db, actor, rows[:8]),
        )
    return result


async def summary(
    db: AsyncSession, actor: Actor, start: date, end: date, f: Filters | None = None
) -> Data:
    actor.require("analytics")
    days = (end - start).days + 1
    if not 1 <= days <= 731 or start.year < 1902 or end.year >= 9999:
        raise DomainError("invalid_period", "Выберите период не более двух лет", 422)
    filters = f or Filters()
    current = await period_report(db, actor, start, end, filters, details=True)
    previous = await period_report(
        db, actor, start - timedelta(days=days), start - timedelta(days=1), filters, details=False
    )
    return dict(**current, previous=previous["metrics"], start=start, end=end)


async def report(db: AsyncSession, actor: Actor, f: Filters) -> Data:
    end = f.end or actor.today
    return await summary(db, actor, f.start or end - timedelta(days=29), end, f)
