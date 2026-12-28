"""Synchronization runs inside the existing database transaction and outbox worker."""

import asyncio
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import LEADERS, Actor, get_actor
from app.core.config import settings
from app.core.errors import DomainError, conflict, forbidden
from app.core.events import audit, notify_managers
from app.db.models import Membership, User
from app.db.query import scoped_get
from app.modules.orders.policy import get_order

from .bitrix24 import Bitrix24Provider
from .configuration import configuration, provider_name
from .models import CRMDeal, SyncJob
from .projection import sync_order
from .providers import CRMError, CRMProvider, LocalCRMProvider
from .queue import on_order_change, schedule
from .schemas import Config, ConnectionTest
from .webhooks import attach_inbound_order, receive

__all__ = [
    "attach_inbound_order",
    "check_connection",
    "manual_sync",
    "on_failure",
    "on_order_change",
    "retry",
    "run_sync",
    "update_stage",
]
MAX_ATTEMPTS = 5


def _provider(db: AsyncSession, actor: Actor, config: Config) -> CRMProvider:
    if config.configured and config.provider == "local":
        return LocalCRMProvider(db, actor.org_id)
    if (
        config.configured
        and config.provider == "bitrix24"
        and settings.bitrix24_webhook
        and actor.org_id == settings.bitrix24_org_id
        and not settings.demo
        and not actor.org.demo
    ):
        return Bitrix24Provider(actor.org_id, settings.bitrix24_webhook)
    raise CRMError("Проверьте конфигурацию CRM для этой организации.")


async def check_connection(db: AsyncSession, actor: Actor) -> ConnectionTest:
    actor.require("integrations")
    config = await configuration(db, actor)
    try:
        provider = _provider(db, actor, config)
        await provider.test()
    except CRMError as exc:
        return ConnectionTest(ok=False, provider=config.provider, message=exc.message)
    return ConnectionTest(
        ok=True,
        provider=config.provider,
        message="Локальная CRM доступна"
        if config.provider == "local"
        else "Поля сделок Bitrix24 доступны",
    )


async def update_stage(
    db: AsyncSession,
    actor: Actor,
    deal_id: UUID,
    stage: str,
) -> CRMDeal:
    actor.require("crm")
    deal = await scoped_get(db, CRMDeal, actor.org_id, deal_id, lock=True)
    if provider_name(actor.org) != "local" or deal.provider != "local":
        raise forbidden()
    deal.stage = stage
    await audit(db, actor, "crm.stage", "deal", deal.id, {"stage": stage})
    await db.flush()
    return deal


async def manual_sync(db: AsyncSession, actor: Actor, order_id: UUID) -> SyncJob:
    actor.require("crm")
    config = await configuration(db, actor)
    if not config.configured:
        raise DomainError("crm_disabled", "Подключение CRM не настроено.", 409)
    order = await get_order(db, actor, order_id, lock=True)
    pending = await db.scalar(
        select(SyncJob)
        .where(
            SyncJob.org_id == actor.org_id,
            SyncJob.provider == config.provider,
            SyncJob.order_id == order.id,
            SyncJob.status.in_(("queued", "processing")),
            SyncJob.direction == "outbound",
        )
        .order_by(SyncJob.created_at.desc())
        .limit(1)
    )
    if pending:
        return pending
    job = SyncJob(
        org_id=actor.org_id,
        provider=config.provider,
        order_id=order.id,
        member_id=actor.member_id,
        number=order.number,
        event_key=f"manual:{uuid4()}",
    )
    db.add(job)
    await db.flush()
    await audit(db, actor, "crm.requested", "sync", job.id, {"order_id": str(order.id)})
    if config.provider == "local":
        await _execute(db, job)
    else:
        await schedule(db, job)
    return job


async def retry(db: AsyncSession, actor: Actor, job_id: UUID) -> SyncJob:
    actor.require("crm")
    job = await scoped_get(db, SyncJob, actor.org_id, job_id, lock=True)
    if job.status != "failed" or job.provider != provider_name(actor.org):
        raise conflict("Повтор доступен только для ошибок текущего подключения.")
    job.status = "queued"
    job.member_id = actor.member_id
    job.error = None
    await audit(db, actor, "crm.retry", "sync", job.id)
    if job.provider == "local":
        await _execute(db, job)
    else:
        await schedule(db, job)
    await db.flush()
    return job


async def _executor(db: AsyncSession, job: SyncJob) -> Actor:
    member_id = job.member_id
    # A configured automation or a verified incoming event belongs to the organization.
    # Manual jobs always retain the requesting member and re-check that member's rights.
    if member_id is None:
        member_id = await db.scalar(
            select(Membership.id)
            .join(User, User.id == Membership.user_id)
            .where(
                Membership.org_id == job.org_id,
                Membership.role.in_(LEADERS),
                Membership.active,
                User.active,
            )
            .order_by((Membership.role == "owner").desc(), Membership.created_at)
            .limit(1)
        )
    if not member_id:
        raise forbidden()
    actor = await get_actor(db, job.org_id, member_id)
    actor.require("crm")
    return actor


async def _fail(db: AsyncSession, job: SyncJob, message: str) -> None:
    job.status = "failed"
    job.error = message[:500]
    await notify_managers(
        db,
        job.org_id,
        "crm.failed",
        "Сбой синхронизации CRM",
        job.error,
        f"crm.failed:{job.id}:{job.attempts}",
        "/crm",
    )


async def _execute(db: AsyncSession, job: SyncJob) -> None:
    job.status = "processing"
    job.attempts += 1
    try:
        async with db.begin_nested():
            actor = await _executor(db, job)
            config = await configuration(db, actor)
            if config.provider != job.provider or (
                job.event_key.startswith(f"{job.provider}:order:") and not config.auto_sync
            ):
                raise CRMError("Подключение отключено или изменилось.")
            provider = _provider(db, actor, config)
            async with asyncio.timeout(45):
                if job.direction == "inbound":
                    await receive(db, actor, job, config, provider)
                elif job.order_id:
                    deal = await sync_order(db, actor, job.order_id, config, provider)
                    job.external_id = deal.external_id
                else:
                    raise CRMError("Не указан заказ для синхронизации.")
            await audit(db, actor, "crm.completed", "sync", job.id, {"provider": job.provider})
            await db.flush()
    except (CRMError, DomainError, IntegrityError, TimeoutError) as exc:
        # The savepoint may expire fields assigned while processing an inbound event.
        await db.refresh(job)
        if isinstance(exc, TimeoutError):
            failure = CRMError("Превышено время ожидания CRM.", temporary=True)
        elif isinstance(exc, CRMError):
            failure = exc
        elif isinstance(exc, DomainError):
            failure = CRMError(exc.message)
        else:
            failure = CRMError("Обнаружена конфликтующая привязка. Проверьте карточки вручную.")
        if failure.temporary and job.attempts % MAX_ATTEMPTS:
            job.status = "queued"
            job.error = failure.message
            delay = max(2 ** (job.attempts % MAX_ATTEMPTS), failure.retry_after)
            await schedule(db, job, delay)
        else:
            await _fail(db, job, failure.message)
    else:
        job.status = "completed"
        job.error = None
    await db.flush()


async def _pending(
    db: AsyncSession,
    org_id: UUID,
    payload: dict[str, Any],
) -> SyncJob | None:
    job = await db.scalar(
        select(SyncJob)
        .where(
            SyncJob.org_id == org_id,
            SyncJob.id == UUID(payload["job_id"]),
            SyncJob.status == "queued",
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return job if job and job.attempts == payload.get("attempt") else None


async def run_sync(db: AsyncSession, org_id: UUID, payload: dict[str, Any]) -> None:
    job = await _pending(db, org_id, payload)
    if job:
        await _execute(db, job)


async def on_failure(db: AsyncSession, org_id: UUID, payload: dict[str, Any], error: str) -> None:
    job = await _pending(db, org_id, payload)
    if job:
        job.attempts += 1
        await _fail(db, job, "Фоновый обработчик исчерпал попытки. Проверьте журнал заданий.")
