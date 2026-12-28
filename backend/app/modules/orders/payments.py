from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.dedup import claim
from app.core.errors import conflict
from app.core.events import audit
from app.core.schemas import Data, fields
from app.db.models import Order, Payment
from app.db.query import scoped_get
from app.modules.orders.policy import get_order
from app.modules.orders.schemas import PaymentInput

PAYMENT_FIELDS = "id order_id created_at amount kind voided note void_reason"


def serialize(row: Payment) -> Data:
    return fields(row, PAYMENT_FIELDS)


def balances(
    ledger: list[Payment], total: Decimal, deposit: Decimal
) -> tuple[Decimal, Decimal, str]:
    paid = held = Decimal("0.00")
    refunded = False
    for entry in ledger:
        if entry.voided:
            continue
        match entry.kind:
            case "refund":
                paid -= entry.amount
                refunded = True
            case "payment":
                paid += entry.amount
            case "deposit_return":
                held -= entry.amount
            case "deposit":
                held += entry.amount
        if paid < 0 or paid > total or held < 0 or held > deposit:
            raise conflict("Операция нарушает остаток оплаты или залога")
    status = (
        "paid" if paid == total else "partial" if paid else "refunded" if refunded else "unpaid"
    )
    return paid, held, status


async def reconcile(db: AsyncSession, row: Order) -> None:
    ledger = list(
        await db.scalars(
            select(Payment)
            .where(Payment.org_id == row.org_id, Payment.order_id == row.id)
            .order_by(Payment.created_at, Payment.id)
        )
    )
    row.paid, row.deposit_held, row.payment_status = balances(ledger, row.total, row.deposit)
    if row.status == "completed" and row.deposit_held:
        raise conflict("Завершённый заказ не может удерживать залог")
    row.version += 1
    await db.flush()


async def pay(
    db: AsyncSession, actor: Actor, order_id: UUID, data: PaymentInput, key: str
) -> Payment:
    actor.require("payments")
    order = await get_order(db, actor, order_id, lock=True)
    uid, fresh = await claim(
        db, actor.org_id, f"payment:{order_id}", key, data.model_dump(mode="json")
    )
    if not fresh:
        return await scoped_get(db, Payment, actor.org_id, uid)
    if order.status == "cancelled" and data.kind in {"payment", "deposit"}:
        raise conflict("Для отменённого заказа доступны только возвраты")
    entry = Payment(id=uid, order_id=order.id, org_id=actor.org_id, **data.model_dump())
    db.add(entry)
    await db.flush()
    await reconcile(db, order)
    await audit(
        db,
        actor,
        "payment." + data.kind,
        "order",
        order.id,
        {"amount": str(data.amount), "payment_id": str(uid)},
    )
    return entry


async def void(db: AsyncSession, actor: Actor, payment_id: UUID, reason: str) -> Payment:
    actor.require("payments")
    payment = await scoped_get(db, Payment, actor.org_id, payment_id)
    row = await get_order(db, actor, payment.order_id, lock=True)
    await db.refresh(payment)
    if payment.voided:
        raise conflict("Операция уже аннулирована")
    payment.voided = True
    payment.void_reason = reason
    await reconcile(db, row)
    await audit(
        db,
        actor,
        "payment.void",
        "order",
        row.id,
        {"payment_id": str(payment.id), "reason": reason},
    )
    return payment
