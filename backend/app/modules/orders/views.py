from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import MANAGERS, Actor
from app.core.schemas import Data, Filters, fields
from app.db.base import utcnow
from app.db.models import (
    Customer,
    Equipment,
    Membership,
    Order,
    OrderHistory,
    OrderItem,
    Payment,
    Task,
    User,
)
from app.db.query import ordered, page, search
from app.modules.customers import service as customers
from app.modules.inventory.capacity import equipment_rows, free_counts
from app.modules.orders import payments
from app.modules.orders.policy import CLOSED, get_order, transitions, visible
from app.modules.orders.rentals import bookings, lines
from app.modules.tasks import service as tasks

ORDER_FIELDS = (
    "id number customer_id manager_id assignee_id source address notes priority status deadline "
    "start_date end_date currency subtotal total discount deposit delivery_fee paid payment_status "
    "deposit_held version created_at updated_at possible_duplicate_id cancel_reason external_id crm_id"
)


def query(actor: Actor, f: Filters) -> Select[Order]:
    stmt = visible(actor)
    if f.q:
        stmt = stmt.join(Customer, Order.customer_id == Customer.id).where(
            Customer.org_id == actor.org_id,
            search(
                f.q,
                Order.number,
                Order.address,
                Customer.name,
                Customer.last_name,
                Customer.company,
                Customer.phone,
            ),
        )
    for key in (
        "status",
        "priority",
        "source",
        "payment_status",
        "assignee_id",
        "manager_id",
        "customer_id",
    ):
        if value := getattr(f, key):
            stmt = stmt.where(getattr(Order, key) == value)
    if f.start:
        stmt = stmt.where(Order.end_date > f.start)
    if f.end:
        stmt = stmt.where(Order.start_date <= f.end)
    if f.overdue is not None:
        late = (
            Order.deadline.is_not(None) & (Order.deadline < utcnow()) & Order.status.not_in(CLOSED)
        )
        stmt = stmt.where(late if f.overdue else ~late)
    if f.unassigned is not None:
        stmt = (
            stmt.where(Order.assignee_id.is_(None), Order.status.not_in(CLOSED))
            if f.unassigned
            else stmt.where(Order.assignee_id.is_not(None))
        )
    if f.category_id or f.equipment_id:
        product = (
            select(OrderItem.order_id)
            .join(Equipment, Equipment.id == OrderItem.equipment_id)
            .where(OrderItem.org_id == actor.org_id, Equipment.org_id == actor.org_id)
        )
        if f.category_id:
            product = product.where(Equipment.category_id == f.category_id)
        if f.equipment_id:
            product = product.where(Equipment.id == f.equipment_id)
        stmt = stmt.where(Order.id.in_(product))
    return ordered(
        stmt,
        Order,
        f,
        "number created_at updated_at status priority total start_date end_date deadline payment_status",
    )


async def summaries(db: AsyncSession, actor: Actor, rows: list[Order]) -> list[Data]:
    if not rows:
        return []
    people = {
        mid: name
        for mid, name in await db.execute(
            select(Membership.id, User.name)
            .join(User)
            .where(
                Membership.org_id == actor.org_id,
                Membership.id.in_(
                    [mid for r in rows for mid in (r.manager_id, r.assignee_id) if mid]
                ),
            )
        )
    }
    clients = {
        cid: f"{name} {last}".strip()
        for cid, name, last in await db.execute(
            select(Customer.id, Customer.name, Customer.last_name).where(
                Customer.org_id == actor.org_id, Customer.id.in_([r.customer_id for r in rows])
            )
        )
    }
    result = []
    now = utcnow()
    for row in rows:
        item = fields(row, ORDER_FIELDS)
        item.update(
            customer_name=clients.get(row.customer_id, ""),
            manager_name=people.get(row.manager_id) if row.manager_id else None,
            assignee_name=people.get(row.assignee_id) if row.assignee_id else None,
            overdue=bool(row.deadline and row.deadline < now and row.status not in CLOSED),
            transitions=transitions(actor, row),
        )
        if actor.role not in MANAGERS:
            item.update(crm_id=None, external_id=None, possible_duplicate_id=None)
        result.append(item)
    return result


async def list_orders(db: AsyncSession, actor: Actor, f: Filters) -> Data:
    rows, total = await page(db, query(actor, f), f)
    return f.result(await summaries(db, actor, rows), total)


async def order_detail(db: AsyncSession, actor: Actor, order_id: UUID) -> Data:
    row = await get_order(db, actor, order_id)
    org = actor.org_id
    result = (await summaries(db, actor, [row]))[0]
    items = await lines(db, row)
    reservations = await bookings(db, row)
    stock = await equipment_rows(db, org, [line.equipment_id for line in items])
    free = await free_counts(
        db, org, list(stock.values()), row.start_date, row.end_date, exclude=row.id
    )
    result["days"] = (row.end_date - row.start_date).days
    result["items"] = [
        dict(
            **fields(line, "equipment_id name sku quantity unit_price total"),
            available=free[line.equipment_id],
            returned=reservations[line.equipment_id].returned
            if line.equipment_id in reservations
            else 0,
        )
        for line in items
    ]
    history = await db.scalars(
        select(OrderHistory)
        .where(OrderHistory.org_id == org, OrderHistory.order_id == row.id)
        .order_by(OrderHistory.created_at, OrderHistory.id)
    )
    result["history"] = [
        dict(
            status=h.status,
            created_at=h.created_at,
            actor_name=h.actor_name,
            reason=h.reason if actor.role in MANAGERS or h.status == "cancelled" else None,
        )
        for h in history
    ]
    result.update(payments=[], tasks=[], customer=None)
    if actor.can("payments"):
        result["payments"] = [
            payments.serialize(p)
            for p in await db.scalars(
                select(Payment)
                .where(Payment.org_id == org, Payment.order_id == row.id)
                .order_by(Payment.created_at.desc())
            )
        ]
    if actor.can("tasks.read"):
        result["tasks"] = await tasks.summaries(
            db,
            actor,
            list(
                await db.scalars(
                    tasks.visible(actor)
                    .where(Task.order_id == row.id)
                    .order_by(Task.created_at.desc())
                )
            ),
        )
    if actor.can("customers.read"):
        result["customer"] = await customers.customer_detail(db, actor, row.customer_id)
    return result
