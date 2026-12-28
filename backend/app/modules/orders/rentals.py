from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.errors import check_version, conflict, forbidden
from app.core.events import notify_managers
from app.db.base import utcnow
from app.db.models import Order, OrderItem, Reservation, Task
from app.modules.inventory.capacity import ensure_capacity, equipment_rows, physical
from app.modules.inventory.service import movement
from app.modules.orders.events import changed
from app.modules.orders.policy import OUT, get_order, transitions
from app.modules.orders.pricing import money, order_total, rental_price
from app.modules.orders.schemas import ReturnLine


async def lines(db: AsyncSession, row: Order) -> list[OrderItem]:
    return list(
        await db.scalars(
            select(OrderItem)
            .where(OrderItem.org_id == row.org_id, OrderItem.order_id == row.id)
            .order_by(OrderItem.equipment_id)
        )
    )


async def bookings(db: AsyncSession, row: Order) -> dict[UUID, Reservation]:
    return {
        r.equipment_id: r
        for r in await db.scalars(
            select(Reservation).where(
                Reservation.org_id == row.org_id, Reservation.order_id == row.id
            )
        )
    }


async def reserve(db: AsyncSession, row: Order) -> None:
    items = await lines(db, row)
    catalog = await ensure_capacity(
        db,
        row.org_id,
        {line.equipment_id: line.quantity for line in items},
        row.start_date,
        row.end_date,
    )
    for line in items:
        db.add(
            Reservation(
                org_id=row.org_id,
                order_id=row.id,
                equipment_id=line.equipment_id,
                start_date=row.start_date,
                end_date=row.end_date,
                quantity=line.quantity,
            )
        )
        movement(db, catalog[line.equipment_id], "reserved", line.quantity, order_id=row.id)


async def issue(db: AsyncSession, actor: Actor, row: Order) -> None:
    reservations = await bookings(db, row)
    if not reservations or any(r.status != "reserved" for r in reservations.values()):
        raise conflict("Бронирование недоступно")
    # Account for an early issue, or a late pickup, and outstanding physical loans.
    start, end = (
        min(actor.today, row.start_date),
        max(actor.today + timedelta(days=1), row.end_date),
    )
    catalog = await ensure_capacity(
        db, row.org_id, {k: r.quantity for k, r in reservations.items()}, start, end, exclude=row.id
    )
    out = {
        key: qty
        for key, qty in await db.execute(
            select(Reservation.equipment_id, func.sum(Reservation.quantity - Reservation.returned))
            .where(
                Reservation.org_id == actor.org_id,
                Reservation.status == "issued",
                Reservation.equipment_id.in_(catalog.keys()),
            )
            .group_by(Reservation.equipment_id)
        )
    }
    for key, r in reservations.items():
        if out.get(key, 0) + r.quantity > physical(catalog[key]):
            raise conflict("Предыдущая выдача ещё не возвращена")
        r.start_date = start
        r.status = "issued"
        r.issued_at = utcnow()
        movement(db, catalog[key], "issued", r.quantity, order_id=row.id)


async def release(db: AsyncSession, row: Order) -> None:
    reservations = await bookings(db, row)
    catalog = await equipment_rows(db, row.org_id, list(reservations), lock=True)
    for key, r in reservations.items():
        if r.status != "reserved":
            raise conflict("Перед отменой требуется возврат")
        r.status = "cancelled"
        movement(db, catalog[key], "cancelled", r.quantity, order_id=row.id)
    for task in await db.scalars(
        select(Task)
        .where(
            Task.org_id == row.org_id,
            Task.order_id == row.id,
            Task.status.not_in(("done", "cancelled")),
        )
        .with_for_update()
    ):
        task.status = "cancelled"
        task.version += 1


async def process_return(
    db: AsyncSession, actor: Actor, row: Order, items: list[ReturnLine] | None, note: str
) -> None:
    if row.status not in OUT or "returned" not in transitions(actor, row):
        raise forbidden()
    reservations = await bookings(db, row)
    if items is None:
        items = [
            ReturnLine(equipment_id=k, quantity=r.quantity - r.returned)
            for k, r in reservations.items()
            if r.status == "issued"
        ]
    keys = [it.equipment_id for it in items]
    if not keys or len(set(keys)) != len(keys) or not set(keys).issubset(reservations):
        raise conflict("Проверьте позиции возврата")
    catalog = await equipment_rows(db, actor.org_id, keys, lock=True)
    for item in items:
        r = reservations[item.equipment_id]
        if (
            r.status != "issued"
            or r.returned + item.quantity > r.quantity
            or item.damaged > item.quantity
        ):
            raise conflict("Проверьте количество к возврату и число повреждений")
        product = catalog[r.equipment_id]
        r.returned += item.quantity
        if r.returned == r.quantity:
            r.status = "returned"
            r.returned_at = utcnow()
        movement(db, product, "returned", item.quantity, note, row.id)
        if item.damaged:
            product.damaged += item.damaged
            movement(db, product, "damaged", item.damaged, note, row.id)
            await notify_managers(
                db,
                row.org_id,
                "equipment.damaged",
                "Проверьте будущие брони",
                f"{product.name} · повреждено {item.damaged}",
                f"damage:{row.id}:{row.version}:{product.id}",
                "/equipment",
            )
    if all(r.status == "returned" for r in reservations.values()):
        row.status = "returned"
    row.version += 1
    await db.flush()
    await changed(db, actor, row, "rental.returned", note or None, history=True)


async def return_items(
    db: AsyncSession, actor: Actor, order_id: UUID, version: int, items: list[ReturnLine], note: str
) -> Order:
    row = await get_order(db, actor, order_id, lock=True)
    check_version(row.version, version)
    await process_return(db, actor, row, items, note)
    return row


async def extend(
    db: AsyncSession, actor: Actor, order_id: UUID, version: int, end_date: date
) -> Order:
    actor.require("orders.write")
    row = await get_order(db, actor, order_id, lock=True)
    check_version(row.version, version)
    days = (end_date - row.start_date).days
    if (
        row.status in {"new", "clarification", "completed", "cancelled", "returned"}
        or end_date <= row.end_date
        or days > actor.org.max_rental_days
    ):
        raise conflict("Проверьте новый срок и статус аренды")
    reservations = await bookings(db, row)
    if any(r.returned for r in reservations.values()):
        raise conflict("После частичного возврата продление оформляется отдельным заказом")
    await ensure_capacity(
        db,
        row.org_id,
        {k: r.quantity for k, r in reservations.items()},
        row.start_date,
        end_date,
        exclude=row.id,
    )
    subtotal = Decimal(0)
    for item in await lines(db, row):
        item.unit_price = rental_price(item.daily_rate, item.weekly_rate, days)
        item.total = money(item.unit_price * item.quantity)
        subtotal += item.total
        reservations[item.equipment_id].end_date = end_date
    row.subtotal = money(subtotal)
    row.total = order_total(subtotal, row.discount, row.delivery_fee)
    if row.paid and row.paid < row.total:
        row.payment_status = "partial"
    previous = row.end_date
    row.end_date = end_date
    row.version += 1
    await db.flush()
    await changed(db, actor, row, "rental.extended", f"{previous} → {end_date}", history=True)
    return row


async def transition(
    db: AsyncSession,
    actor: Actor,
    order_id: UUID,
    status: str,
    version: int,
    reason: str | None = None,
) -> Order:
    row = await get_order(db, actor, order_id, lock=True)
    check_version(row.version, version)
    if status not in transitions(actor, row):
        raise conflict("Эта смена статуса недоступна. Обновите карточку заказа")
    if status == "confirmed":
        await reserve(db, row)
    elif status == "cancelled":
        if not (reason and reason.strip()):
            raise conflict("Укажите причину отмены")
        row.cancel_reason = reason.strip()
        await release(db, row)
    elif status == "issued":
        await issue(db, actor, row)
    elif status == "returned":
        await process_return(db, actor, row, None, reason or "")
        return row
    elif status == "completed":
        if row.deposit_held > 0:
            raise conflict("Сначала оформите возврат залога")
        row.completed_at = utcnow()
    row.status = status
    row.version += 1
    await db.flush()
    await changed(db, actor, row, "order.status", reason, history=True)
    if status == "confirmed" and actor.org.auto_assign and not row.assignee_id:
        from app.modules.orders.assignment import assign

        return await assign(db, actor, row.id, row.version)
    return row
