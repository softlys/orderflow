"""Outbox jobs are scoped by tenant, selected provider and event identity."""

from contextvars import ContextVar
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.events import enqueue
from app.db.models import Order

from .configuration import provider_name
from .models import CRMConnection, SyncJob

inbound_event: ContextVar[bool] = ContextVar("inbound_event", default=False)


async def schedule(db: AsyncSession, job: SyncJob, delay: int = 0) -> None:
    await enqueue(
        db,
        job.org_id,
        "crm.sync",
        {"job_id": str(job.id), "attempt": job.attempts},
        f"crm:{job.id}:{job.attempts}",
        delay_seconds=delay,
    )


async def record_event(
    db: AsyncSession,
    org_id: UUID,
    provider: str,
    event_key: str,
    *,
    member_id: UUID | None = None,
    order: Order | None = None,
    external_id: str | None = None,
) -> None:
    job = await db.scalar(
        insert(SyncJob)
        .values(
            org_id=org_id,
            provider=provider,
            event_key=event_key,
            member_id=member_id,
            order_id=order.id if order else None,
            number=order.number if order else None,
            external_id=external_id,
            direction="outbound" if order else "inbound",
        )
        .on_conflict_do_nothing(index_elements=["org_id", "event_key"])
        .returning(SyncJob)
    )
    if job:
        await schedule(db, job)


async def on_order_change(db: AsyncSession, actor: Actor, order: Order) -> None:
    """An organization-admin opt-in covers orders from all channels, including customers."""
    provider = provider_name(actor.org)
    if provider == "disabled" or inbound_event.get() or order.org_id != actor.org_id:
        return
    enabled = await db.scalar(
        select(CRMConnection.auto_sync).where(
            CRMConnection.org_id == actor.org_id,
            CRMConnection.provider == provider,
        )
    )
    if enabled:
        await db.flush()
        await record_event(
            db, actor.org_id, provider, f"{provider}:order:{order.id}:{order.version}", order=order
        )
