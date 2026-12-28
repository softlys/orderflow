"""Secrets remain deployment configuration. An organization can change mappings only."""

import re
from urllib.parse import urlsplit

from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.config import settings
from app.core.errors import DomainError
from app.core.events import audit
from app.db.models import Organization

from .models import CRMConnection
from .schemas import STAGES, Config, ConnectionUpdate, CRMName

_CLOUD = re.compile(
    r"[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.bitrix24\."
    r"(?:com|ru|by|kz|eu|de|es|fr|pl|in|it|ua|uz|com\.br|com\.tr|co\.uk|cn|vn|mx|id|ae)"
)


def webhook_host(secret: SecretStr | None) -> str:
    if secret:
        raw = secret.get_secret_value()
        try:
            url = urlsplit(raw)
            host = url.hostname or ""
            if (
                url.scheme == "https"
                and _CLOUD.fullmatch(host)
                and url.netloc == host
                and not url.query
                and not url.fragment
                and re.fullmatch(r"/rest/[1-9]\d{0,14}/[a-zA-Z0-9_-]{8,128}/?", url.path)
                and raw == f"https://{host}{url.path}"
            ):
                return host
        except ValueError:
            raise DomainError(
                "invalid_crm", "Проверьте настройки подключения Bitrix24.", 422
            ) from None
    raise DomainError("invalid_crm", "Требуется HTTPS webhook облачного портала Bitrix24.", 422)


def provider_name(org: Organization) -> CRMName:
    if not org.features.get("crm", True) or settings.crm_provider == "disabled":
        return "disabled"
    if settings.demo or org.demo or settings.crm_provider == "local":
        return "local"
    if org.id != settings.bitrix24_org_id:
        return "disabled"
    return "bitrix24"


def is_configured(provider: CRMName) -> bool:
    if provider == "local":
        return True
    if provider == "bitrix24":
        try:
            return bool(webhook_host(settings.bitrix24_webhook))
        except DomainError:
            return False
    return False


async def configuration(db: AsyncSession, actor: Actor) -> Config:
    actor.require("crm")
    provider = provider_name(actor.org)
    record = await db.scalar(
        select(CRMConnection).where(
            CRMConnection.org_id == actor.org_id,
            CRMConnection.provider == provider,
        )
    )
    defaults = STAGES if provider == "bitrix24" else {key: key.upper() for key in STAGES}
    return Config(
        provider=provider,
        configured=is_configured(provider),
        stages=defaults | (record.stages if record else {}),
        fields=record.fields if record else {},
        responsible_id=record.responsible_id if record else None,
        auto_sync=bool(record and record.auto_sync),
    )


async def configure(db: AsyncSession, actor: Actor, changes: ConnectionUpdate) -> Config:
    actor.require("integrations")
    actor.require("crm")
    provider = provider_name(actor.org)
    if provider == "disabled":
        raise DomainError("crm_disabled", "CRM отключена для этой организации.", 409)
    await db.execute(
        insert(CRMConnection)
        .values(org_id=actor.org_id, provider=provider)
        .on_conflict_do_nothing(index_elements=["org_id", "provider"])
    )
    record = (
        await db.scalars(
            select(CRMConnection)
            .where(
                CRMConnection.org_id == actor.org_id,
                CRMConnection.provider == provider,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).one()
    if changes.stages is not None:
        record.stages = record.stages | changes.stages
    if changes.fields is not None:
        record.fields = changes.fields
    if "responsible_id" in changes.model_fields_set:
        record.responsible_id = changes.responsible_id
    if changes.auto_sync is not None:
        record.auto_sync = changes.auto_sync
    await audit(
        db,
        actor,
        "crm.configured",
        "crm",
        record.id,
        {"changed": sorted(changes.model_fields_set), "provider": provider},
    )
    await db.flush()
    return await configuration(db, actor)
