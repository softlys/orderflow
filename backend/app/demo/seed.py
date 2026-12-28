"""Build a reproducible, isolated rental history in one PostgreSQL transaction."""

import argparse
import asyncio
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from random import Random
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import delete, insert, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import get_actor
from app.core.config import settings
from app.core.dedup import fingerprint
from app.db.base import TenantEntity, utcnow
from app.db.models import (
    AuditLog,
    Category,
    Comment,
    Customer,
    Equipment,
    Membership,
    Movement,
    Notification,
    Order,
    OrderCounter,
    OrderHistory,
    OrderItem,
    Organization,
    Payment,
    Reservation,
    Task,
    User,
)
from app.db.registry import Base
from app.db.session import Session, engine
from app.demo.catalog import RENTORA, SECOND, TEAM, inventory, people, uid
from app.modules.crm import demo as crm
from app.modules.imports import demo as imports
from app.modules.leads import demo as leads
from app.modules.orders.policy import TRANSITIONS
from app.modules.orders.pricing import money, order_total, rental_price

ZERO = Decimal("0.00")
TENANTS = (RENTORA, SECOND)
FLOW = (
    "new",
    "confirmed",
    "assigned",
    "preparing",
    "ready",
    "delivering",
    "issued",
    "awaiting_return",
    "returned",
    "completed",
)
OPEN = ("new", "clarification", "confirmed", "assigned", "preparing", "ready", "delivering")


def plans(now: datetime, rng: Random) -> list[tuple[datetime, str, date, date]]:
    """Each historical rental finishes before the seed clock, even just after midnight."""
    today = now.date()
    rows: list[tuple[datetime, str, date, date]] = []
    for i in range(540):
        age = rng.randint(3, 180)
        created = datetime.combine(
            today - timedelta(days=age), time(rng.randint(8, 17), rng.randrange(60)), now.tzinfo
        )
        start = created.date() + timedelta(days=1)
        end = start + timedelta(days=rng.randint(1, min(8, age - 2)))
        rows.append((created, "cancelled" if i % 12 == 0 else "completed", start, end))
    for i in range(36):
        status = ("returned", "issued", "awaiting_return", "issued")[i % 4]
        start = today - timedelta(days=rng.randint(2, 6))
        created = datetime.combine(
            start - timedelta(days=1), time(14, rng.randrange(60)), now.tzinfo
        )
        end = today + timedelta(days=-1 if status == "returned" else rng.randint(1, 5))
        rows.append((created, status, start, end))
    for i in range(70):
        status = OPEN[i % len(OPEN)]
        created = now - timedelta(minutes=5 + i * 13 + max(0, i - 10) * 70)
        start = today + timedelta(days=0 if status == "delivering" else rng.randint(0, 5))
        rows.append((created, status, start, start + timedelta(days=rng.randint(1, 7))))
    return sorted(rows, key=lambda row: row[0])


def timeline(
    created: datetime, status: str, start: date, end: date, delivery: bool, now: datetime
) -> dict[str, datetime]:
    if status in {"clarification", "cancelled"}:
        stages = ["new", status]
    else:
        stages = list(FLOW[: FLOW.index(status) + 1])
        if not delivery and "delivering" in stages:
            stages.remove("delivering")
    if any(b not in TRANSITIONS[a] for a, b in zip(stages, stages[1:], strict=False)):
        raise RuntimeError("The order workflow has changed")
    issued = datetime.combine(start, time(10), now.tzinfo)
    returned = datetime.combine(end, time(11), now.tzinfo)
    if "issued" in stages:
        count = stages.index("issued")
        events = {
            step: created + (issued - created) * i / count
            for i, step in enumerate(stages[: count + 1])
        }
        if "awaiting_return" in stages:
            events["awaiting_return"] = min(returned, now) - timedelta(hours=2)
        if "returned" in stages:
            events["returned"] = returned
        if status == "completed":
            events["completed"] = returned + timedelta(hours=1)
        return events
    elapsed = min((now - created) * 3 / 4, timedelta(hours=5))
    return {step: created + elapsed * i / max(1, len(stages) - 1) for i, step in enumerate(stages)}


class History:
    """Stage rows in batches. A per-day stock ledger also covers completed bookings."""

    def __init__(
        self,
        org: Organization,
        team: list[Membership],
        catalog: list[Equipment],
        now: datetime,
        rng: Random,
    ):
        self.org, self.rng, self.now = org, rng, now
        self.names = {m.id: t[0] for m, t in zip(team, TEAM, strict=True)}
        self.workers = [
            m for m in team if m.role in {"employee", "warehouse", "courier"} and m.available
        ]
        self.catalog = [p for p in catalog if p.status == "available"]
        self.load: Counter[tuple[UUID, date]] = Counter()
        self.counters: Counter[int] = Counter()
        self.rows: dict[type[TenantEntity], list[dict[str, Any]]] = defaultdict(list)

    def add(self, table: type[TenantEntity], when: datetime, **data: Any) -> None:
        self.rows[table].append(dict(org_id=self.org.id, created_at=when, updated_at=when, **data))

    def products(
        self, order_id: UUID, start: date, end: date, events: dict[str, datetime]
    ) -> tuple[Decimal, Decimal]:
        days = (end - start).days
        dates = [start + timedelta(days=i) for i in range(days)]
        wanted = self.rng.choice([1, 1, 1, 2, 2, 3])
        subtotal = deposit = ZERO
        for item in self.rng.sample(self.catalog, len(self.catalog)):
            free = item.quantity - max(self.load[item.id, day] for day in dates)
            if free < 1:
                continue
            qty = min(free, self.rng.choice([1, 1, 1, 2, 3]))
            unit = rental_price(item.daily_rate, item.weekly_rate, days)
            subtotal += unit * qty
            deposit += item.deposit * qty
            self.add(
                OrderItem,
                events["new"],
                order_id=order_id,
                equipment_id=item.id,
                name=item.name,
                sku=item.sku,
                quantity=qty,
                unit_price=unit,
                total=unit * qty,
                deposit=item.deposit,
                daily_rate=item.daily_rate,
                weekly_rate=item.weekly_rate,
            )
            if "cancelled" not in events:
                for day in dates:
                    self.load[item.id, day] += qty
            if "confirmed" in events:
                returned = "returned" in events
                state = "returned" if returned else "issued" if "issued" in events else "reserved"
                self.add(
                    Reservation,
                    events["confirmed"],
                    order_id=order_id,
                    equipment_id=item.id,
                    start_date=start,
                    end_date=end,
                    quantity=qty,
                    returned=qty if returned else 0,
                    status=state,
                    issued_at=events.get("issued"),
                    returned_at=events.get("returned"),
                )
                for stage, kind in (
                    ("confirmed", "reserved"),
                    ("issued", "issued"),
                    ("returned", "returned"),
                ):
                    if stage in events:
                        self.add(
                            Movement,
                            events[stage],
                            equipment_id=item.id,
                            order_id=order_id,
                            kind=kind,
                            quantity=qty,
                            note="",
                        )
            wanted -= 1
            if not wanted:
                return subtotal, deposit
        raise RuntimeError("Insufficient demo inventory")

    def financials(self, order: Order, events: dict[str, datetime], index: int) -> None:
        order.paid = order.deposit_held = ZERO
        order.payment_status = "unpaid"
        if "confirmed" not in events:
            return
        if "issued" in events or index % 4:
            order.paid = order.total if "issued" in events or index % 3 else money(order.total / 2)
            order.payment_status = "paid" if order.paid == order.total else "partial"
            self.add(
                Payment, events["confirmed"], order_id=order.id, amount=order.paid, kind="payment"
            )
        if "issued" in events:
            self.add(
                Payment, events["issued"], order_id=order.id, amount=order.deposit, kind="deposit"
            )
            if "returned" in events:
                self.add(
                    Payment,
                    events["returned"],
                    order_id=order.id,
                    amount=order.deposit,
                    kind="deposit_return",
                )
            else:
                order.deposit_held = order.deposit

    def task(self, order: Order, events: dict[str, datetime], index: int) -> None:
        if not order.assignee_id:
            return
        first = events["assigned"]
        stage = {"assigned": "new", "preparing": "in_progress", "ready": "review"}.get(
            order.status, "done"
        )
        if stage == "in_progress" and index % 3 == 0:
            stage = "accepted"
        if stage == "in_progress" and index % 7 == 0:
            stage = "rework"
        done = events.get("ready") if stage == "done" else None
        deadline = first + timedelta(minutes=self.rng.randint(75, 540))
        if stage != "done" and index % 2:
            deadline = max(first + timedelta(minutes=15), self.now + timedelta(hours=2))
        self.add(
            Task,
            first,
            id=uid(f"task-{index}"),
            order_id=order.id,
            assignee_id=order.assignee_id,
            title=f"Подготовить заказ {order.number}",
            description="Проверить комплектность, подготовить документы и оформить выдачу.",
            status=stage,
            deadline=deadline,
            completed_at=done,
            priority=order.priority,
            rework=int(stage == "rework"),
            checklist=[
                {
                    "text": "Проверить комплектность",
                    "done": stage in {"done", "review", "in_progress"},
                },
                {"text": "Подготовить документы", "done": stage in {"done", "review"}},
            ],
        )
        self.rows[Task][-1]["updated_at"] = done or events[order.status]

    def order(
        self, index: int, customer: Customer, created: datetime, status: str, start: date, end: date
    ) -> Order:
        rng = self.rng
        delivery = status == "delivering" or rng.randrange(3) != 0
        events = timeline(created, status, start, end, delivery, self.now)
        key = uid(f"order-{index}")
        subtotal, deposit = self.products(key, start, end, events)
        fee = self.org.delivery_fee if delivery else ZERO
        discount = money(subtotal * Decimal("0.05")) if index % 9 == 0 else ZERO
        self.counters[created.year] += 1
        number = f"ORD-{created.year}-{self.counters[created.year]:06d}"
        worker = rng.choice(self.workers) if "assigned" in events else None
        if status in ("assigned", "preparing", "ready") and self.counters[created.year] % 3 == 0:
            worker = self.workers[0]
        deadline = datetime.combine(start, time(18), self.now.tzinfo)
        if "issued" in events:
            deadline = datetime.combine(end, time(15), self.now.tzinfo)
        elif status in OPEN and index % 6 == 0:
            deadline = created + timedelta(hours=3)
        deadline = max(created + timedelta(hours=1), deadline)
        order = Order(
            id=key,
            org_id=self.org.id,
            customer_id=customer.id,
            number=number,
            currency=self.org.currency,
            created_at=created,
            updated_at=events[status],
            status=status,
            version=len(events),
            start_date=start,
            end_date=end,
            manager_id=customer.manager_id,
            assignee_id=worker.id if worker else None,
            completed_at=events.get("completed"),
            deadline=deadline,
            source=rng.choice(
                [
                    "telegram",
                    "telegram",
                    "telegram",
                    "web",
                    "web",
                    "import",
                    "api",
                    "leadpilot",
                    "bitrix24",
                ]
            ),
            priority=rng.choice(["normal", "normal", "normal", "normal", "high", "low", "urgent"]),
            address=customer.addresses[0] if delivery else "",
            subtotal=subtotal,
            discount=discount,
            delivery_fee=fee,
            deposit=deposit,
            total=order_total(subtotal, discount, fee),
            cancel_reason="Клиент перенёс работы" if status == "cancelled" else None,
        )
        lines = self.rows[OrderItem]
        order.fingerprint = fingerprint(
            (
                customer.id,
                start,
                end,
                sorted(
                    (str(row["equipment_id"]), row["quantity"])
                    for row in lines[-3:]
                    if row["order_id"] == key
                ),
            )
        )
        customer.last_activity = max(customer.last_activity, events[status])
        self.financials(order, events, index)
        self.task(order, events, index)
        assert customer.manager_id
        name = self.names[customer.manager_id]
        for stage, timestamp in events.items():
            self.add(
                OrderHistory,
                timestamp,
                order_id=key,
                actor_name=name,
                status=stage,
                reason=order.cancel_reason if stage == "cancelled" else None,
            )
            if stage in {"new", status}:
                self.add(
                    AuditLog,
                    timestamp,
                    member_id=customer.manager_id,
                    actor_name=name,
                    action="order.created" if stage == "new" else "order.status",
                    entity="order",
                    entity_id=key,
                    details={"status": stage, "total": str(order.total)},
                )
        if index % 3 == 0 or status in OPEN:
            self.add(
                Comment,
                created,
                entity="order",
                entity_id=key,
                author=name,
                body="Позвонить за 30 минут до доставки."
                if delivery
                else "Самовывоз со склада. Подготовить инструкцию.",
            )
        return order

    async def save(self, db: AsyncSession, orders: list[Order]) -> None:
        db.add_all(orders)
        db.add_all(
            [
                OrderCounter(org_id=self.org.id, year=year, value=value)
                for year, value in self.counters.items()
            ]
        )
        await db.flush()
        for table, rows in self.rows.items():
            await db.execute(insert(table), rows)


async def workshop(db: AsyncSession, owner: Membership, now: datetime) -> None:
    org = Organization(
        id=SECOND, name="Мастерская «Линия»", demo=True, created_at=now - timedelta(days=150)
    )
    db.add(org)
    await db.flush()
    category = Category(org_id=org.id, name="Инструменты")
    member = Membership(org_id=org.id, user_id=owner.user_id, role="administrator")
    db.add_all([member, category])
    await db.flush()
    db.add(
        Customer(
            org_id=org.id,
            name="Вадим",
            last_name="Кедров",
            email="studio@example.com",
            source="web",
            manager_id=member.id,
        )
    )
    db.add(
        Equipment(
            org_id=org.id,
            category_id=category.id,
            name="Аккумуляторная дрель",
            sku="LIN-01",
            quantity=3,
            daily_rate=Decimal("480"),
            weekly_rate=Decimal("2750"),
            deposit=Decimal("1400"),
        )
    )
    await db.flush()


async def prepare(db: AsyncSession, reset: bool) -> bool:
    configured = make_url(settings.database_url).database
    if not settings.demo or not configured or not configured.endswith("_demo"):
        raise RuntimeError("Seeding requires APP_ENV=demo and a dedicated *_demo database")
    if await db.scalar(text("select current_database()")) != configured:
        raise RuntimeError("Database mismatch")
    await db.execute(text("select pg_advisory_xact_lock(80410091)"))
    tenants = (await db.scalars(select(Organization).with_for_update())).all()
    if any(not row.demo or row.id not in TENANTS for row in tenants):
        raise RuntimeError("Refusing to modify a database with unrelated tenants")
    if not tenants:
        return True
    if not reset:
        if len(tenants) != len(TENANTS):
            raise RuntimeError("Incomplete demo. Use --reset to rebuild the sample tenants")
        return False
    ids = list(await db.scalars(select(Membership.user_id).where(Membership.org_id.in_(TENANTS))))
    await db.execute(delete(Organization).where(Organization.demo, Organization.id.in_(TENANTS)))
    await db.execute(delete(User).where(User.id.in_(ids), ~User.id.in_(select(Membership.user_id))))
    return True


async def seed(reset: bool = False) -> None:
    Base.registry.configure()
    async with Session.begin() as db:
        if not await prepare(db, reset):
            print("OrderFlow demo is already initialized.")
            return
        rng = Random(26061)
        org = Organization(
            id=RENTORA,
            name="Rentora",
            demo=True,
            delivery_fee=Decimal("1200.00"),
            created_at=utcnow() - timedelta(days=365),
        )
        db.add(org)
        await db.flush()
        now = utcnow().astimezone(ZoneInfo(org.timezone))
        team, customers = await people(db, org, rng)
        catalog = await inventory(db, org, rng)
        await workshop(db, team[0], now)
        history = History(org, team, catalog, now, rng)
        orders = []
        schedule = plans(now, rng)
        for i, (created, status, start, end) in enumerate(schedule):
            eligible = [c for c in customers if c.created_at < created - timedelta(minutes=15)]
            customer = (
                customers[0]
                if i in (0, len(schedule) - 1, len(schedule) - 6)
                else rng.choice(eligible)
            )
            order = history.order(i, customer, created, status, start, end)
            orders.append(order)
        await history.save(db, orders)
        actor = await get_actor(db, org.id, team[0].id)
        for module in (imports, leads, crm):
            await module.seed(db, actor, orders, customers, catalog)
        for i, order in enumerate(reversed(orders[-10:])):
            db.add(
                Notification(
                    org_id=org.id,
                    member_id=actor.member_id,
                    kind="order.created",
                    key=f"welcome:{order.id}",
                    title="Новый заказ",
                    body=order.number,
                    link=f"/orders/{order.id}",
                    read=i >= 3,
                    created_at=order.created_at,
                )
            )
        await db.flush()
    print(f"OrderFlow demo ready. {len(orders)} orders across two isolated workspaces.")


async def run(reset: bool) -> None:
    try:
        await seed(reset)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Initialize OrderFlow demo data")
    parser.add_argument("--reset", action="store_true", help="Replace the two demo organizations")
    asyncio.run(run(parser.parse_args().reset))
