"""Bitrix24 outgoing webhooks supply an object ID. Read the actual state back over REST."""

import hmac
import re
import time
from urllib.parse import parse_qsl

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.config import settings
from app.core.errors import DomainError, conflict, forbidden
from app.core.events import audit
from app.db.models import Order, Organization
from app.modules.leads.models import Lead

from .configuration import provider_name, webhook_host
from .models import CRMContact, CRMDeal, SyncJob
from .providers import CRMError, CRMProvider, Snapshot
from .queue import inbound_event, record_event
from .schemas import Config


def _matches(expected: str, actual: str) -> bool:
    return hmac.compare_digest(expected.encode(), actual.encode())


async def accept_event(db: AsyncSession, body: bytes) -> None:
    token = settings.bitrix24_event_token
    member = settings.bitrix24_member_id
    org_id = settings.bitrix24_org_id
    if (
        settings.demo
        or settings.crm_provider != "bitrix24"
        or not org_id
        or not token
        or not member
        or not settings.bitrix24_webhook
        or len(body) > 32768
    ):
        raise forbidden()
    try:
        pairs = parse_qsl(
            body.decode("utf-8"),
            max_num_fields=64,
            keep_blank_values=True,
            strict_parsing=True,
            errors="strict",
        )
        data = dict(pairs)
        domain = webhook_host(settings.bitrix24_webhook)
        stamp = int(data.get("ts", "0"))
    except (ValueError, DomainError):
        raise forbidden() from None
    event = data.get("event", "").upper()
    external_id = data.get("data[FIELDS][ID]", "")
    if (
        len(data) != len(pairs)
        or not _matches(token.get_secret_value(), data.get("auth[application_token]", ""))
        or not _matches(member, data.get("auth[member_id]", ""))
        or not _matches(domain, data.get("auth[domain]", ""))
        or abs(int(time.time()) - stamp) > 300
        or event not in {"ONCRMDEALADD", "ONCRMDEALUPDATE"}
        or not re.fullmatch(r"[1-9]\d{0,17}", external_id)
    ):
        raise forbidden()
    org = await db.get(Organization, org_id)
    if not org or provider_name(org) != "bitrix24":
        raise forbidden()
    await record_event(
        db, org_id, "bitrix24", f"bitrix24:{event}:{external_id}:{stamp}", external_id=external_id
    )


async def _receive_inquiry(db: AsyncSession, actor: Actor, state: Snapshot) -> None:
    from app.modules.leads.service import create_lead

    actor.require("leads")
    key = f"deal:{state.external_id}"
    existing = await db.scalar(
        select(Lead.id).where(
            Lead.org_id == actor.org_id,
            Lead.source == "bitrix24",
            Lead.external_id == key,
        )
    )
    if existing:
        return
    customer_id = None
    if state.contact_id:
        customer_id = await db.scalar(
            select(CRMContact.customer_id).where(
                CRMContact.org_id == actor.org_id,
                CRMContact.provider == "bitrix24",
                CRMContact.external_id == state.contact_id,
            )
        )
    message = f"{state.title}\n{state.comments}".strip() or f"Bitrix24 #{state.external_id}"
    await create_lead(
        db, actor, message, source="bitrix24", external_id=key, customer_id=customer_id
    )


async def attach_inbound_order(
    db: AsyncSession,
    actor: Actor,
    order: Order,
    external_id: str,
) -> None:
    actor.require("crm")
    if (
        actor.org_id != order.org_id
        or provider_name(actor.org) != "bitrix24"
        or not re.fullmatch(r"deal:[1-9]\d{0,17}", external_id)
    ):
        raise forbidden()
    remote = external_id.removeprefix("deal:")
    match = await db.scalar(
        select(Order.id).where(
            Order.org_id == actor.org_id, Order.crm_id == remote, Order.id != order.id
        )
    )
    if match:
        raise conflict("Сделка уже привязана к другому заказу.")
    order.crm_id = remote
    await db.flush()


async def receive(
    db: AsyncSession,
    actor: Actor,
    job: SyncJob,
    config: Config,
    provider: CRMProvider,
) -> None:
    from app.modules.orders.service import transition

    actor.require("crm")
    if not job.external_id or job.org_id != actor.org_id or job.provider != "bitrix24":
        raise forbidden()
    state = await provider.get_deal(job.external_id)
    order = await db.scalar(
        select(Order)
        .where(
            Order.org_id == actor.org_id,
            Order.crm_id == state.external_id,
        )
        .with_for_update()
    )
    if not order:
        await _receive_inquiry(db, actor, state)
        return
    job.order_id = order.id
    job.number = order.number
    if config.stages[order.status] != state.stage:
        choices = [status for status, value in config.stages.items() if value == state.stage]
        if len(choices) != 1:
            raise CRMError("Стадия не сопоставлена однозначно. Уточните настройки CRM.")
        token = inbound_event.set(True)
        try:
            await transition(db, actor, order.id, choices[0], order.version, "Событие Bitrix24")
        finally:
            inbound_event.reset(token)
    deal = await db.scalar(
        select(CRMDeal).where(
            CRMDeal.org_id == actor.org_id,
            CRMDeal.provider == "bitrix24",
            CRMDeal.order_id == order.id,
        )
    )
    if deal:
        deal.stage = state.stage
    await audit(db, actor, "crm.inbound", "order", order.id, {"stage": state.stage})
