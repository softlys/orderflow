"""Process a PostgreSQL outbox row and its business writes in a single transaction."""

import asyncio
import logging
from datetime import datetime, timedelta
from time import perf_counter
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import DomainError
from app.core.observability import log
from app.db.base import utcnow
from app.db.models import OutboxEvent
from app.db.session import Session
from app.modules.crm import service as crm
from app.modules.imports import service as imports

from . import delivery
from .runtime import serve


async def dispatch(db: AsyncSession, event: OutboxEvent) -> bool:
    match event.kind:
        case "imports.run":
            await imports.run_import(db, event.org_id, event.payload)
        case "crm.sync":
            await crm.run_sync(db, event.org_id, event.payload)
        case "auth.reset":
            return await delivery.reset_password(db, event)
        case "notify.email" | "notify.telegram":
            return await delivery.deliver(db, event)
        case _:
            raise DomainError("unknown_event", "Неизвестный тип задания.", 422)
    return True


async def _terminal(db: AsyncSession, event: OutboxEvent) -> None:
    callback = {"imports.run": imports.on_failure, "crm.sync": crm.on_failure}.get(event.kind)
    if callback:
        try:
            async with db.begin_nested():
                await callback(db, event.org_id, event.payload, event.error or "failed")
        except Exception as exc:
            # Even a malformed payload must leave the ready queue.
            log(
                "outbox.failure_callback",
                service="worker",
                level=logging.ERROR,
                event_id=event.id,
                org_id=event.org_id,
                error=type(exc).__name__,
            )


async def process_one(
    db: AsyncSession,
    *,
    org_id: UUID | None = None,
    now: datetime | None = None,
) -> bool:
    current = now or utcnow()
    query = select(OutboxEvent).where(
        OutboxEvent.status == "pending", OutboxEvent.available_at <= current
    )
    if org_id is not None:
        query = query.where(OutboxEvent.org_id == org_id)
    event = await db.scalar(
        query.order_by(OutboxEvent.available_at, OutboxEvent.id)
        .limit(1)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    if not event:
        return False
    started = perf_counter()
    event.attempts += 1
    try:
        async with db.begin_nested():
            completed = await dispatch(db, event)
    except Exception as exc:
        # Keep error text, secrets and private payloads out of persistent logs and metrics.
        event.error = type(exc).__name__
        permanent = isinstance(exc, DomainError) and 400 <= exc.status < 500 and exc.status != 429
        if permanent or event.attempts >= settings.worker_attempts:
            event.status = "failed"
            await _terminal(db, event)
        else:
            delay = min(900, 2**event.attempts)
            event.available_at = max(current, utcnow()) + timedelta(seconds=delay)
    else:
        event.status = "done" if completed else "skipped"
        event.error = None
    await db.flush()
    log(
        "outbox.processed",
        service="worker",
        level=logging.WARNING if event.error else logging.INFO,
        org_id=event.org_id,
        event_id=event.id,
        kind=event.kind,
        attempts=event.attempts,
        status=event.status,
        duration_ms=round((perf_counter() - started) * 1000, 1),
        error=event.error,
    )
    return True


async def run_once(*, org_id: UUID | None = None) -> bool:
    async with Session.begin() as db:
        return await process_one(db, org_id=org_id)


if __name__ == "__main__":
    asyncio.run(serve("worker", run_once, 1.0))
