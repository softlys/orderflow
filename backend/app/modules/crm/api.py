from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select

from app.api.deps import DB, Current
from app.core.errors import DomainError
from app.core.schemas import Filters
from app.db.query import ordered, page, search

from . import service
from .configuration import configuration, configure, provider_name
from .models import CRMContact, CRMDeal, SyncJob
from .schemas import (
    Config,
    ConnectionTest,
    ConnectionUpdate,
    DealView,
    Page,
    SyncInput,
    SyncView,
    UpdateStage,
)
from .webhooks import accept_event

router = APIRouter(prefix="/integrations", tags=["CRM"])


@router.get("/crm")
async def details(db: DB, actor: Current) -> Config:
    return await configuration(db, actor)


@router.put("/crm")
async def update(db: DB, actor: Current, data: ConnectionUpdate) -> Config:
    return await configure(db, actor, data)


@router.post("/crm/test")
async def check(db: DB, actor: Current) -> ConnectionTest:
    return await service.check_connection(db, actor)


@router.post("/crm/sync")
async def sync(db: DB, actor: Current, data: SyncInput) -> SyncView:
    return SyncView.model_validate(await service.manual_sync(db, actor, data.order_id))


@router.get("/crm/jobs")
async def journal(db: DB, actor: Current, filters: Annotated[Filters, Query()]) -> Page[SyncView]:
    actor.require("crm")
    query = select(SyncJob).where(
        SyncJob.org_id == actor.org_id, SyncJob.provider == provider_name(actor.org)
    )
    if filters.q:
        query = query.where(search(filters.q, SyncJob.number, SyncJob.external_id))
    if filters.status:
        query = query.where(SyncJob.status == filters.status)
    query = ordered(query, SyncJob, filters, "created_at status number attempts")
    jobs, total = await page(db, query, filters)
    return Page[SyncView](
        items=[SyncView.model_validate(job) for job in jobs],
        total=total,
        page=filters.page,
        page_size=filters.size,
    )


@router.post("/crm/jobs/{job_id}/retry")
async def retry(db: DB, actor: Current, job_id: UUID) -> SyncView:
    return SyncView.model_validate(await service.retry(db, actor, job_id))


def _deal(deal: CRMDeal, customer: str) -> DealView:
    return DealView(
        id=deal.id,
        order_id=deal.order_id,
        number=deal.number,
        customer_name=customer,
        amount=deal.amount,
        currency=deal.currency,
        stage=deal.stage,
        provider=deal.provider,
        external_id=deal.external_id,
        updated_at=deal.updated_at,
    )


@router.get("/crm/deals")
async def sales(db: DB, actor: Current, filters: Annotated[Filters, Query()]) -> Page[DealView]:
    actor.require("crm")
    provider = provider_name(actor.org)
    query = (
        select(CRMDeal, CRMContact.name)
        .join(CRMContact, CRMContact.id == CRMDeal.contact_id)
        .where(
            CRMDeal.org_id == actor.org_id,
            CRMContact.org_id == actor.org_id,
            CRMDeal.provider == provider,
            CRMContact.provider == provider,
        )
    )
    if filters.q:
        query = query.where(search(filters.q, CRMDeal.number, CRMContact.name, CRMDeal.external_id))
    if filters.status:
        query = query.where(CRMDeal.stage == filters.status)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    records = (
        await db.execute(
            query.order_by(CRMDeal.updated_at.desc(), CRMDeal.id)
            .offset(filters.offset)
            .limit(filters.size)
        )
    ).all()
    return Page[DealView](
        items=[_deal(d, name) for d, name in records],
        total=total or 0,
        page=filters.page,
        page_size=filters.size,
    )


@router.patch("/crm/deals/{deal_id}")
async def local_stage(db: DB, actor: Current, deal_id: UUID, data: UpdateStage) -> DealView:
    deal = await service.update_stage(db, actor, deal_id, data.stage)
    name = await db.scalar(
        select(CRMContact.name).where(
            CRMContact.org_id == actor.org_id,
            CRMContact.id == deal.contact_id,
        )
    )
    return _deal(deal, name or "")


@router.post("/bitrix24/events", status_code=202)
async def events(db: DB, request: Request) -> dict[str, bool]:
    """Accept signed portal callbacks. Authenticated browser sessions are not used here."""
    if request.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
        raise DomainError("invalid_content_type", "Ожидается событие в формате формы.", 415)
    await accept_event(db, await request.body())
    return {"ok": True}
