"""Build the outbound payload, then store a stable, tenant-scoped mirror of provider IDs."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.errors import conflict
from app.db.models import Comment, Customer, Order
from app.db.query import scoped_get
from app.modules.orders.policy import get_order

from .models import CRMContact, CRMDeal
from .providers import ContactSpec, CRMProvider, DealSpec
from .schemas import Config


async def _public_comments(db: AsyncSession, order: Order) -> str:
    values = await db.scalars(
        select(Comment.body)
        .where(
            Comment.org_id == order.org_id,
            Comment.entity == "order",
            Comment.entity_id == order.id,
            Comment.internal.is_(False),
        )
        .order_by(Comment.created_at.desc())
        .limit(10)
    )
    return "\n".join(reversed(list(values)))[:4000]


async def sync_order(
    db: AsyncSession,
    actor: Actor,
    order_id: UUID,
    config: Config,
    provider: CRMProvider,
) -> CRMDeal:
    actor.require("crm")
    order = await get_order(db, actor, order_id, lock=True)
    customer = await scoped_get(db, Customer, actor.org_id, order.customer_id, lock=True)
    contact = await db.scalar(
        select(CRMContact)
        .where(
            CRMContact.org_id == actor.org_id,
            CRMContact.provider == config.provider,
            CRMContact.customer_id == customer.id,
        )
        .with_for_update()
    )
    deal = await db.scalar(
        select(CRMDeal)
        .where(
            CRMDeal.org_id == actor.org_id,
            CRMDeal.provider == config.provider,
            CRMDeal.order_id == order.id,
        )
        .with_for_update()
    )
    contact_spec = ContactSpec(
        customer.id,
        customer.name,
        customer.last_name,
        customer.phone,
        customer.email,
        contact.external_id if contact else None,
    )
    existing = deal.external_id if deal else None
    if not existing and config.provider == "bitrix24" and order.source == "bitrix24":
        existing = order.crm_id if order.crm_id and order.crm_id.isdecimal() else None
    # Deliberately omit internal order notes. Only explicitly public comments are sent.
    spec = DealSpec(
        order.id,
        order.number,
        order.total,
        order.currency,
        config.stages[order.status],
        await _public_comments(db, order),
        config.responsible_id,
        {dest: str(getattr(order, field)) for field, dest in config.fields.items()},
        existing,
    )
    contact_key, deal_key = await provider.sync(contact_spec, spec)
    if not contact:
        linked = await db.scalar(
            select(CRMContact.customer_id).where(
                CRMContact.org_id == actor.org_id,
                CRMContact.provider == config.provider,
                CRMContact.external_id == contact_key,
            )
        )
        if linked and linked != customer.id:
            raise conflict("Внешний контакт связан с другой карточкой клиента.")
        contact = CRMContact(
            org_id=actor.org_id,
            customer_id=customer.id,
            provider=config.provider,
            external_id=contact_key,
        )
        db.add(contact)
    contact.name = f"{customer.name} {customer.last_name}".strip()
    contact.email = customer.email
    contact.phone = customer.phone
    customer.crm_id = contact_key
    await db.flush()
    if not deal:
        deal = CRMDeal(
            org_id=actor.org_id,
            provider=config.provider,
            order_id=order.id,
            external_id=deal_key,
            number=order.number,
        )
        db.add(deal)
    deal.stage = spec.stage
    deal.amount = spec.amount
    deal.currency = spec.currency
    deal.contact_id = contact.id
    deal.responsible_id = spec.responsible_id
    deal.fields = spec.fields
    deal.comments = spec.comments
    order.crm_id = deal_key
    await db.flush()
    return deal
