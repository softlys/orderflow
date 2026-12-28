"""Generate reviewable inquiries and historical conversions linked to actual demo order lines."""

from collections import defaultdict
from datetime import timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.config import settings
from app.core.errors import forbidden
from app.db.base import utcnow
from app.db.models import Customer, Equipment, Order, OrderItem

from .models import AIExtraction, Lead
from .rules import draft, extract
from .schemas import Product
from .service import create_lead

_REQUESTS = (
    "Здравствуйте! Нужно три генератора на пять дней с доставкой в пятницу. Бюджет до 50 тысяч рублей.",
    "На следующей неделе выездная выставка. Сколько стоит четыре прожектора на три дня?",
    "Нужен компрессор на сутки, заберу сам завтра. Подскажите, что есть в наличии?",
    "Срочно ищу два перфоратора и одну дрель на неделю с доставкой на объект.",
    "Подберите, пожалуйста, строительный пылесос для уборки после ремонта. Бюджет 8 тысяч рублей.",
    "Хочу продлить аренду на два дня. К кому можно обратиться?",
    "Нужна тепловая пушка на два дня и генератор 5 кВт. Возможен самовывоз?",
    "Планируем монтаж, потребуется сварочный аппарат на неделю. Доставка послезавтра.",
)


async def seed(
    db: AsyncSession,
    actor: Actor,
    orders: list[Order],
    customers: list[Customer],
    equipment: list[Equipment],
) -> None:
    if settings.app_env not in {"test", "demo"} or not actor.org.demo:
        raise forbidden()
    available = [c for c in customers if c.org_id == actor.org_id and c.status != "archived"]
    for index, message in reversed(list(enumerate(_REQUESTS))):
        customer = available[index % len(available)] if available else None
        record = await create_lead(
            db,
            actor,
            message,
            source="telegram" if index % 2 == 0 else "web",
            customer_id=customer.id if customer else None,
        )
        record.created_at = utcnow() - timedelta(minutes=5 + index * 36)
    examples = sorted(
        [o for o in orders if o.org_id == actor.org_id and o.source == "leadpilot"],
        key=lambda order: order.created_at,
        reverse=True,
    )
    if not examples:
        examples = sorted(
            [o for o in orders if o.org_id == actor.org_id and o.source == "telegram"],
            key=lambda order: order.created_at,
            reverse=True,
        )[:30]
    rows = await db.scalars(
        select(OrderItem)
        .where(
            OrderItem.org_id == actor.org_id,
            OrderItem.order_id.in_([o.id for o in examples]),
        )
        .order_by(OrderItem.sku)
    )
    by_order: dict[UUID, list[OrderItem]] = defaultdict(list)
    for row in rows:
        by_order[row.order_id].append(row)
    for order in examples:
        if order.id not in by_order:
            continue
        lines = by_order[order.id]
        request = ", ".join(f"{line.quantity} шт. {line.name}" for line in lines)
        created = order.created_at - timedelta(minutes=10)
        days = (order.end_date - order.start_date).days
        method = "с доставкой" if order.address else "самовывоз"
        message = f"Нужна аренда с {order.start_date} на {days} дней, {method}. Позиции: {request}."
        info = extract(
            message, created.astimezone(ZoneInfo(actor.org.timezone)).date(), order.currency
        )
        # Historical reviewed drafts are based on the actual order, including operator corrections.
        info.items = [
            Product(product=line.name[:120], quantity=line.quantity) for line in lines[:20]
        ]
        info.missing_fields = []
        lead = Lead(
            org_id=actor.org_id,
            customer_id=order.customer_id,
            manager_id=order.manager_id,
            source="telegram" if order.source == "telegram" else "web",
            message=message,
            order_id=order.id,
            status="converted",
            created_at=created,
            updated_at=order.created_at,
            draft_reply=draft(info),
        )
        db.add(lead)
        await db.flush()
        db.add(
            AIExtraction(
                org_id=actor.org_id,
                lead_id=lead.id,
                provider="local",
                data=info.model_dump(mode="json"),
                created_at=created,
                updated_at=order.created_at,
            )
        )
    await db.flush()
