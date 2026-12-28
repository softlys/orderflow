"""A lead is an editable proposal. Only an authorized explicit submission creates an order."""

from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.errors import DomainError, conflict, forbidden, missing
from app.core.events import audit, notify_managers
from app.db.models import Customer, Membership, User
from app.modules.orders.schemas import OrderInput

from .analysis import analyze, configuration
from .models import AIExtraction, Lead
from .rules import draft, enrich
from .schemas import EditLead


async def _customer(db: AsyncSession, actor: Actor, customer_id: UUID | None) -> Customer | None:
    if customer_id is None:
        return None
    customer = await db.scalar(
        select(Customer).where(
            Customer.org_id == actor.org_id,
            Customer.id == customer_id,
            Customer.status != "archived",
            Customer.merged_into.is_(None),
        )
    )
    if not customer:
        raise missing()
    return customer


async def _manager(db: AsyncSession, actor: Actor, manager_id: UUID | None) -> UUID | None:
    query = (
        select(Membership.id)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.org_id == actor.org_id,
            Membership.active,
            User.active,
            Membership.role.in_(("manager", "owner", "administrator")),
        )
    )
    if manager_id:
        if not await db.scalar(query.where(Membership.id == manager_id)):
            raise missing()
        return manager_id
    if actor.role == "manager":
        return actor.member_id
    return await db.scalar(
        query.where(Membership.available)
        .order_by((Membership.role == "manager").desc(), Membership.created_at)
        .limit(1)
    )


async def create_lead(
    db: AsyncSession,
    actor: Actor,
    message: str,
    *,
    customer_id: UUID | None = None,
    manager_id: UUID | None = None,
    source: str = "web",
    external_id: str | None = None,
) -> Lead:
    if actor.role == "customer":
        if (
            source != "telegram"
            or not actor.org.features.get("leads", True)
            or not customer_id
            or actor.customer_id != customer_id
            or manager_id is not None
        ):
            raise forbidden()
    else:
        actor.require("leads")
    message = message.strip()
    if not 1 <= len(message) <= 4000 or "\x00" in message:
        raise DomainError("invalid_lead", "Введите сообщение от 1 до 4000 символов.", 422)
    if external_id:
        # Serialize retries even before the first row exists. A unique constraint is the last guard.
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:k,0))"),
            {"k": f"lead:{actor.org_id}:{source}:{external_id}"},
        )
        existing = await db.scalar(
            select(Lead).where(
                Lead.org_id == actor.org_id,
                Lead.source == source,
                Lead.external_id == external_id,
            )
        )
        if existing:
            if existing.message != message or existing.customer_id != customer_id:
                raise conflict("Идентификатор уже использован для другого обращения.")
            return existing
    await _customer(db, actor, customer_id)
    assigned = await _manager(db, actor, manager_id)
    result = await analyze(db, actor, message)
    lead = Lead(
        org_id=actor.org_id,
        customer_id=customer_id,
        manager_id=assigned,
        message=message,
        source=source,
        external_id=external_id,
        warning=result.warning,
        draft_reply=draft(result.extraction),
    )
    db.add(lead)
    await db.flush()
    db.add(
        AIExtraction(
            org_id=actor.org_id,
            lead_id=lead.id,
            provider=result.provider,
            model=configuration(actor).model
            if result.provider in {"openai", "anthropic"}
            else None,
            data=result.extraction.model_dump(mode="json"),
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
        )
    )
    await audit(
        db, actor, "lead.created", "lead", lead.id, {"source": source, "provider": result.provider}
    )
    await notify_managers(
        db,
        actor.org_id,
        "lead.review",
        "Новое обращение",
        "Проверьте предложенные позиции и уточните условия у клиента.",
        f"lead.review:{lead.id}",
        "/leads",
    )
    await db.flush()
    return lead


async def _lock(db: AsyncSession, actor: Actor, lead_id: UUID) -> Lead:
    actor.require("leads")
    lead = await db.scalar(
        select(Lead)
        .where(
            Lead.id == lead_id,
            Lead.org_id == actor.org_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not lead:
        raise missing()
    return lead


async def edit_lead(db: AsyncSession, actor: Actor, lead_id: UUID, update: EditLead) -> Lead:
    lead = await _lock(db, actor, lead_id)
    if lead.status != "review":
        raise conflict("По обращению уже создан заказ.")
    changed = update.model_fields_set
    if "customer_id" in changed:
        await _customer(db, actor, update.customer_id)
        lead.customer_id = update.customer_id
    if "manager_id" in changed:
        lead.manager_id = (
            await _manager(db, actor, update.manager_id) if update.manager_id else None
        )
    if update.extraction:
        details = await db.scalar(
            select(AIExtraction).where(
                AIExtraction.org_id == actor.org_id,
                AIExtraction.lead_id == lead_id,
            )
        )
        if not details:
            raise missing()
        result = enrich(update.extraction, lead.message)
        details.data = result.model_dump(mode="json")
        lead.draft_reply = draft(result)
    if update.draft_reply:
        lead.draft_reply = update.draft_reply
    await audit(db, actor, "lead.updated", "lead", lead.id, {"fields": sorted(changed)})
    await db.flush()
    return lead


async def confirm_lead(db: AsyncSession, actor: Actor, lead_id: UUID, data: OrderInput) -> Lead:
    from app.modules.orders.service import create_order

    lead = await _lock(db, actor, lead_id)
    actor.require("orders.write")
    if lead.status == "converted":
        return lead
    await _customer(db, actor, data.customer_id)
    manager = await _manager(db, actor, data.manager_id or lead.manager_id)
    inbound = lead.source == "bitrix24"
    # No model-generated field is copied into the order. The operator submits the full form.
    reviewed = data.model_copy(
        update={
            "source": "bitrix24" if inbound else "leadpilot",
            "external_id": lead.external_id if inbound else str(lead.id),
            "manager_id": manager,
        }
    )
    key = str(uuid5(NAMESPACE_URL, f"orderflow:lead:{lead.id}"))
    order = await create_order(db, actor, reviewed, key)
    if inbound and lead.external_id:
        actor.require("crm")
        from app.modules.crm.service import attach_inbound_order

        await attach_inbound_order(db, actor, order, lead.external_id)
    lead.status = "converted"
    lead.order_id = order.id
    lead.customer_id = order.customer_id
    lead.manager_id = order.manager_id
    await audit(db, actor, "lead.converted", "lead", lead.id, {"order_id": str(order.id)})
    await db.flush()
    return lead
