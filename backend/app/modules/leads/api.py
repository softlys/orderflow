from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query

from app.api.deps import DB, Current
from app.modules.orders.schemas import OrderInput

from .analysis import configuration, test_connection
from .schemas import AIConfig, EditLead, LeadPage, LeadView, NewLead
from .service import confirm_lead, create_lead, edit_lead
from .views import lead_detail, list_leads

router = APIRouter(tags=["LeadPilot"])


@router.get("/ai")
async def ai_status(actor: Current) -> AIConfig:
    actor.require("leads")
    return configuration(actor)


@router.post("/ai/test")
async def ai_test(actor: Current) -> dict[str, str | bool]:
    return await test_connection(actor)


@router.get("/leads")
async def browse(
    db: DB,
    actor: Current,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
    q: Annotated[str, Query(max_length=150)] = "",
    status: str | None = None,
) -> LeadPage:
    return await list_leads(db, actor, page, size, q, status)


@router.post("/leads", status_code=201)
async def receive(
    db: DB,
    actor: Current,
    data: NewLead,
    idempotency_key: Annotated[UUID | None, Header()] = None,
) -> LeadView:
    actor.require("leads")
    lead = await create_lead(
        db,
        actor,
        data.message,
        customer_id=data.customer_id,
        manager_id=data.manager_id,
        external_id=str(idempotency_key) if idempotency_key else None,
    )
    return await lead_detail(db, actor, lead.id)


@router.get("/leads/{lead_id}")
async def detail(db: DB, actor: Current, lead_id: UUID) -> LeadView:
    return await lead_detail(db, actor, lead_id)


@router.patch("/leads/{lead_id}")
async def revise(db: DB, actor: Current, lead_id: UUID, data: EditLead) -> LeadView:
    await edit_lead(db, actor, lead_id, data)
    return await lead_detail(db, actor, lead_id)


@router.post("/leads/{lead_id}/confirm")
async def convert(db: DB, actor: Current, lead_id: UUID, data: OrderInput) -> LeadView:
    await confirm_lead(db, actor, lead_id, data)
    return await lead_detail(db, actor, lead_id)
