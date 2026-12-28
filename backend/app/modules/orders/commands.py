from datetime import datetime
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import MANAGERS, Actor, active_member
from app.core.dedup import claim, fingerprint
from app.core.errors import DomainError, check_version, conflict, forbidden, missing
from app.core.events import audit
from app.core.schemas import Data, fields
from app.db.base import utcnow
from app.db.models import Customer, Equipment, Order, OrderCounter, OrderItem
from app.db.query import scoped_get
from app.modules.inventory.capacity import equipment_rows, free_counts
from app.modules.orders.events import changed
from app.modules.orders.policy import get_order
from app.modules.orders.pricing import money, order_total, rental_price
from app.modules.orders.schemas import OrderInput


def validate_actor(actor: Actor, data: OrderInput) -> None:
    if actor.role == "customer":
        if (
            actor.customer_id != data.customer_id
            or data.discount
            or data.manager_id
            or data.external_id
            or data.priority != "normal"
        ):
            raise forbidden()
        if data.start_date < actor.today:
            raise DomainError("past_order", "Выберите дату выдачи не раньше сегодняшней", 422)
    else:
        actor.require("orders.write")
    if (data.end_date - data.start_date).days > actor.org.max_rental_days:
        raise DomainError("rental_limit", "Срок аренды превышает лимит организации", 422)


async def estimate(
    db: AsyncSession, actor: Actor, data: OrderInput, *, lock: bool = False
) -> tuple[Data, dict[UUID, Equipment], Customer]:
    validate_actor(actor, data)
    customer = await scoped_get(db, Customer, actor.org_id, data.customer_id, lock=lock)
    if customer.status == "archived" or customer.merged_into:
        raise conflict("Выберите активного клиента")
    if data.manager_id:
        await active_member(db, actor.org_id, data.manager_id, MANAGERS)
    items = await equipment_rows(
        db, actor.org_id, [line.equipment_id for line in data.items], lock=lock
    )
    available = await free_counts(
        db, actor.org_id, list(items.values()), data.start_date, data.end_date
    )
    days = (data.end_date - data.start_date).days
    lines = []
    subtotal = deposit = Decimal("0")
    for line in data.items:
        item = items[line.equipment_id]
        if item.status != "available":
            if actor.role == "customer":
                raise missing()
            raise conflict("Оборудование снято с выдачи")
        unit = rental_price(item.daily_rate, item.weekly_rate, days)
        total = money(unit * line.quantity)
        subtotal += total
        deposit += item.deposit * line.quantity
        lines.append(
            dict(
                equipment_id=item.id,
                name=item.name,
                sku=item.sku,
                unit_price=unit,
                quantity=line.quantity,
                total=total,
                available=available[item.id],
            )
        )
    delivery = (
        data.delivery_fee
        if actor.role != "customer"
        else (actor.org.delivery_fee if data.address else Decimal(0))
    )
    return (
        dict(
            items=lines,
            subtotal=money(subtotal),
            deposit=money(deposit),
            discount=data.discount,
            delivery_fee=delivery,
            total=order_total(subtotal, data.discount, delivery),
            days=days,
            currency=actor.org.currency,
        ),
        items,
        customer,
    )


async def quote(db: AsyncSession, actor: Actor, data: OrderInput) -> Data:
    pricing, _, _ = await estimate(db, actor, data)
    return pricing


async def next_number(db: AsyncSession, actor: Actor) -> str:
    year = actor.today.year
    number = await db.scalar(
        insert(OrderCounter)
        .values(org_id=actor.org_id, year=year, value=1)
        .on_conflict_do_update(
            index_elements=["org_id", "year"], set_={"value": OrderCounter.value + 1}
        )
        .returning(OrderCounter.value)
    )
    return f"ORD-{year}-{number:06d}"


async def fill(db: AsyncSession, actor: Actor, row: Order, data: OrderInput) -> None:
    pricing, catalog, customer = await estimate(db, actor, data, lock=True)
    for line in pricing["items"]:
        if line["quantity"] > line["available"]:
            raise conflict(f"{line['name']} — доступно {line['available']} на выбранные даты")
    if (row.paid or 0) > pricing["total"] or (row.deposit_held or 0) > pricing["deposit"]:
        raise conflict("Сначала оформите возврат излишка оплаты или залога")
    row.customer_id = customer.id
    row.manager_id = data.manager_id or (
        actor.member_id if actor.role in MANAGERS else customer.manager_id
    )
    row.source = (
        data.source
        if actor.role != "customer"
        else ("telegram" if data.source == "telegram" else "web")
    )
    row.start_date, row.end_date = data.start_date, data.end_date
    row.address = data.address
    row.priority = data.priority
    row.deadline = data.deadline or datetime.combine(
        data.start_date, datetime.min.time().replace(hour=18), ZoneInfo(actor.org.timezone)
    )
    row.notes = data.notes
    row.external_id = data.external_id
    customer.last_activity = utcnow()
    for field in ("currency", "subtotal", "discount", "delivery_fee", "deposit", "total"):
        setattr(row, field, pricing[field])
    if row.paid:
        row.payment_status = "paid" if row.paid == row.total else "partial"
    row.fingerprint = fingerprint(
        (
            customer.id,
            data.start_date,
            data.end_date,
            sorted((str(line.equipment_id), line.quantity) for line in data.items),
        )
    )
    # The customer lock serializes matching submissions even when keys differ.
    similar = (
        select(Order.id)
        .where(
            Order.org_id == actor.org_id,
            Order.customer_id == customer.id,
            Order.status != "cancelled",
            Order.fingerprint == row.fingerprint,
        )
        .order_by(Order.created_at.desc())
        .limit(1)
    )
    if row.id:
        similar = similar.where(Order.id != row.id)
    with db.no_autoflush:
        row.possible_duplicate_id = await db.scalar(similar)
    db.add(row)
    await db.flush()
    for entry in pricing["items"]:
        equipment = catalog[entry["equipment_id"]]
        db.add(
            OrderItem(
                org_id=actor.org_id,
                order_id=row.id,
                daily_rate=equipment.daily_rate,
                weekly_rate=equipment.weekly_rate,
                deposit=equipment.deposit,
                **{k: v for k, v in entry.items() if k != "available"},
            )
        )
    await db.flush()


async def create_order(db: AsyncSession, actor: Actor, data: OrderInput, key: str) -> Order:
    validate_actor(actor, data)
    uid, fresh = await claim(
        db, actor.org_id, f"order:{actor.member_id}", key, data.model_dump(mode="json")
    )
    if not fresh:
        return await get_order(db, actor, uid)
    if data.external_id:
        external = await db.scalar(
            select(Order).where(
                Order.org_id == actor.org_id,
                Order.source == data.source,
                Order.external_id == data.external_id,
            )
        )
        if external:
            raise conflict("Внешний номер уже связан с заказом")
    order = Order(id=uid, org_id=actor.org_id, number=await next_number(db, actor))
    await fill(db, actor, order, data)
    await changed(db, actor, order, "order.created", history=True)
    return order


async def update_order(
    db: AsyncSession, actor: Actor, order_id: UUID, data: OrderInput, version: int
) -> Order:
    actor.require("orders.write")
    row = await get_order(db, actor, order_id, lock=True)
    check_version(row.version, version)
    if row.status not in {"new", "clarification"}:
        raise conflict("Состав заказа зафиксирован после подтверждения")
    if row.customer_id != data.customer_id and (row.crm_id or row.paid or row.deposit_held):
        raise conflict("Нельзя менять клиента у оплаченного или связанного с CRM заказа")
    previous = fields(row, "customer_id start_date end_date total")
    await db.execute(
        delete(OrderItem).where(OrderItem.org_id == actor.org_id, OrderItem.order_id == row.id)
    )
    row.version += 1
    await fill(db, actor, row, data)
    await audit(
        db, actor, "order.repriced", "order", row.id, {k: str(v) for k, v in previous.items()}
    )
    await changed(db, actor, row, "order.updated")
    return row


async def review(db: AsyncSession, actor: Actor, order_id: UUID, version: int) -> Order:
    actor.require("orders.write")
    order = await get_order(db, actor, order_id, lock=True)
    check_version(order.version, version)
    if not order.possible_duplicate_id:
        raise conflict("Совпадений нет")
    await audit(
        db,
        actor,
        "order.distinct",
        "order",
        order.id,
        {"similar": str(order.possible_duplicate_id)},
    )
    order.possible_duplicate_id = None
    order.version += 1
    await db.flush()
    return order
