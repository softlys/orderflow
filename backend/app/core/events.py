from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import MANAGERS, Actor
from app.db.base import utcnow
from app.db.models import AuditLog, Membership, Notification, OutboxEvent


async def audit(
    db: AsyncSession,
    actor: Actor,
    action: str,
    entity: str,
    entity_id: UUID,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            org_id=actor.org_id,
            member_id=actor.member_id,
            actor_name=actor.name,
            action=action,
            entity=entity,
            entity_id=entity_id,
            details=details or {},
        )
    )


async def enqueue(
    db: AsyncSession,
    org_id: UUID,
    kind: str,
    payload: dict[str, Any],
    key: str,
    delay_seconds: int = 0,
) -> None:
    await db.execute(
        insert(OutboxEvent)
        .values(
            org_id=org_id,
            key=key,
            kind=kind,
            payload=payload,
            available_at=utcnow() + timedelta(seconds=delay_seconds),
        )
        .on_conflict_do_nothing(index_elements=["org_id", "key"])
    )


async def notify(
    db: AsyncSession,
    org_id: UUID,
    member_id: UUID,
    kind: str,
    title: str,
    body: str,
    key: str,
    link: str = "",
) -> None:
    member = await db.scalar(
        select(Membership).where(
            Membership.org_id == org_id, Membership.id == member_id, Membership.active
        )
    )
    if not member or (kind == "digest" and not member.preferences.get("digest", True)):
        return
    alert_id = await db.scalar(
        insert(Notification)
        .values(
            org_id=org_id,
            member_id=member.id,
            kind=kind,
            title=title,
            body=body,
            key=key,
            link=link,
            visible=member.preferences.get("web", True),
        )
        .on_conflict_do_nothing(index_elements=["org_id", "member_id", "key"])
        .returning(Notification.id)
    )
    if alert_id:
        for channel in ("telegram", "email"):
            if member.preferences.get(channel) and (channel != "telegram" or member.telegram_id):
                await enqueue(
                    db,
                    org_id,
                    "notify." + channel,
                    {"notification_id": str(alert_id)},
                    f"{channel}:{alert_id}",
                )


async def notify_managers(
    db: AsyncSession, org_id: UUID, kind: str, title: str, body: str, key: str, link: str = ""
) -> None:
    members = await db.scalars(
        select(Membership.id).where(
            Membership.org_id == org_id, Membership.active, Membership.role.in_(MANAGERS)
        )
    )
    for member_id in members:
        await notify(db, org_id, member_id, kind, title, body, key, link)
