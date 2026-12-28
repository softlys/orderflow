from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query
from sqlalchemy import select

from app.api.deps import DB, Current
from app.core.errors import conflict
from app.core.schemas import Data, Filters, Transition, Version
from app.db.models import Payment
from app.modules.orders import payments, schemas, service
from app.modules.orders.policy import get_order

router = APIRouter(tags=["Orders and rentals"])
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


@router.get("/orders")
async def orders(db: DB, actor: Current, f: Annotated[Filters, Query()]) -> Data:
    return await service.list_orders(db, actor, f)


@router.post("/orders/quote")
async def quote(db: DB, actor: Current, data: schemas.OrderInput) -> Data:
    return await service.quote(db, actor, data)


@router.post("/orders", status_code=201)
async def create(db: DB, actor: Current, data: schemas.OrderInput, key: Key) -> Data:
    row = await service.create_order(db, actor, data, key)
    return await service.order_detail(db, actor, row.id)


@router.post("/orders/bulk")
async def bulk(db: DB, actor: Current, data: schemas.BulkOrders) -> Data:
    actor.require("orders.write")
    if len(set(r.id for r in data.orders)) != len(data.orders):
        raise conflict("Заказ выбран дважды")
    for item in sorted(data.orders, key=lambda it: it.id):
        await service.transition(db, actor, item.id, data.status, item.version, data.reason)
    return {"count": len(data.orders)}


@router.get("/orders/{order_id}")
async def detail(db: DB, actor: Current, order_id: UUID) -> Data:
    return await service.order_detail(db, actor, order_id)


@router.get("/order-items")
async def items(db: DB, actor: Current, order_id: UUID) -> list[Data]:
    return list((await service.order_detail(db, actor, order_id))["items"])


@router.put("/orders/{order_id}")
async def edit(db: DB, actor: Current, order_id: UUID, data: schemas.Edit) -> Data:
    order = schemas.OrderInput.model_validate(data.model_dump(exclude={"version"}))
    await service.update_order(db, actor, order_id, order, data.version)
    return await service.order_detail(db, actor, order_id)


@router.post("/orders/{order_id}/copy", status_code=201)
async def copy(db: DB, actor: Current, order_id: UUID, data: schemas.OrderInput, key: Key) -> Data:
    await get_order(db, actor, order_id)
    order = await service.create_order(
        db, actor, data.model_copy(update={"external_id": None}), key
    )
    return await service.order_detail(db, actor, order.id)


@router.post("/orders/{order_id}/transition")
async def change(db: DB, actor: Current, order_id: UUID, data: Transition) -> Data:
    await service.transition(db, actor, order_id, data.status, data.version, data.reason)
    return await service.order_detail(db, actor, order_id)


@router.post("/orders/{order_id}/review")
async def review(db: DB, actor: Current, order_id: UUID, data: Version) -> Data:
    await service.review(db, actor, order_id, data.version)
    return await service.order_detail(db, actor, order_id)


@router.post("/orders/{order_id}/assign")
async def assign(db: DB, actor: Current, order_id: UUID, data: schemas.Assign) -> Data:
    await service.assign(db, actor, order_id, data.version, data.assignee_id)
    return await service.order_detail(db, actor, order_id)


@router.post("/rentals/{order_id}/extend")
async def extend(db: DB, actor: Current, order_id: UUID, data: schemas.Extend) -> Data:
    await service.extend(db, actor, order_id, data.version, data.end_date)
    return await service.order_detail(db, actor, order_id)


@router.post("/rentals/{order_id}/return")
async def return_items(db: DB, actor: Current, order_id: UUID, data: schemas.Return) -> Data:
    await service.return_items(db, actor, order_id, data.version, data.items, data.note)
    return await service.order_detail(db, actor, order_id)


@router.post("/orders/{order_id}/payments", status_code=201)
async def record_payment(
    db: DB, actor: Current, order_id: UUID, data: schemas.PaymentInput, key: Key
) -> Data:
    return payments.serialize(await payments.pay(db, actor, order_id, data, key))


@router.get("/payments")
async def list_payments(db: DB, actor: Current, order_id: UUID) -> list[Data]:
    actor.require("payments")
    await get_order(db, actor, order_id)
    return [
        payments.serialize(p)
        for p in await db.scalars(
            select(Payment)
            .where(Payment.org_id == actor.org_id, Payment.order_id == order_id)
            .order_by(Payment.created_at.desc())
        )
    ]


@router.post("/payments/{payment_id}/void")
async def void(db: DB, actor: Current, payment_id: UUID, data: schemas.Void) -> Data:
    return payments.serialize(await payments.void(db, actor, payment_id, data.reason))
