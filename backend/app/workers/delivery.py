"""Resolve recipients at delivery time. Outbox payloads carry no addresses or plain tokens."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.delivery import send_message
from app.core.access import MANAGERS, Actor, get_actor
from app.core.config import settings
from app.core.errors import DomainError
from app.core.events import audit
from app.core.mail import send_mail
from app.db.base import utcnow
from app.db.models import Invitation, Membership, Notification, OutboxEvent, User
from app.modules.auth.service import issue_token
from app.modules.orders.policy import get_order
from app.modules.tasks.service import get_task


async def reset_password(db: AsyncSession, event: OutboxEvent) -> bool:
    if settings.demo or event.created_at + timedelta(minutes=30) < utcnow():
        return False
    actor = await get_actor(db, event.org_id, UUID(event.payload["member_id"]))
    user = await db.get_one(User, actor.user_id, with_for_update=True, populate_existing=True)
    if actor.org.demo or not user.active or not user.password_hash:
        return False
    # Delayed retries must not invalidate a newer reset or follow a password change.
    if user.updated_at > event.created_at or await db.scalar(
        select(Invitation.id).where(
            Invitation.org_id == event.org_id,
            Invitation.member_id == actor.member_id,
            Invitation.kind == "reset",
            Invitation.created_at > event.created_at,
        )
    ):
        return False
    invitation, token = await issue_token(db, actor, "reset", user.email, actor.role, 30)
    await send_mail(
        user.email,
        "Восстановление пароля OrderFlow",
        "Чтобы сменить пароль, откройте ссылку в течение 30 минут.\n"
        f"{settings.app_url.rstrip('/')}/reset?token={token}\n\n"
        "Если вы не запрашивали смену пароля, просто проигнорируйте это письмо.",
    )
    await audit(db, actor, "password.reset_requested", "invitation", invitation.id)
    return True


async def _authorized(db: AsyncSession, actor: Actor, notice: Notification) -> bool:
    if notice.kind.startswith(("crm.", "lead.", "import.")) or notice.kind == "digest":
        return actor.role in MANAGERS
    # A reassigned task or an employee's change of role can revoke access while queued.
    try:
        if notice.link.startswith("/orders/"):
            await get_order(db, actor, UUID(notice.link.split("/")[2]))
        if notice.link.startswith("/tasks/"):
            await get_task(db, actor, UUID(notice.link.split("/")[2]))
    except (ValueError, DomainError):
        return False
    return True


async def deliver(db: AsyncSession, event: OutboxEvent) -> bool:
    record = (
        await db.execute(
            select(Notification, Membership, User)
            .join(Membership, Notification.member_id == Membership.id)
            .join(User, User.id == Membership.user_id)
            .where(
                Notification.org_id == event.org_id,
                Membership.org_id == event.org_id,
                Notification.id == UUID(event.payload["notification_id"]),
                Membership.active,
                User.active,
            )
        )
    ).one_or_none()
    if not record:
        return False
    notice, member, user = record
    channel = event.kind.removeprefix("notify.")
    if not member.preferences.get(channel, False) or (
        notice.kind == "digest" and not member.preferences.get("digest", True)
    ):
        return False
    actor = await get_actor(db, event.org_id, member.id)
    if not await _authorized(db, actor, notice):
        return False
    body = notice.body
    if (
        notice.link.startswith("/")
        and not notice.link.startswith("//")
        and not any(c in notice.link for c in "\r\n\\")
    ):
        body += "\n" + settings.app_url.rstrip("/") + notice.link
    if channel == "telegram":
        if (
            settings.demo
            or actor.org.demo
            or not actor.can("telegram")
            or event.org_id != settings.telegram_org_id
            or not member.telegram_id
        ):
            return False
        await send_message(member.telegram_id, f"{notice.title}\n{body}")
    else:
        if actor.org.demo and settings.smtp_host not in {"localhost", "127.0.0.1", "mailpit"}:
            return False
        await send_mail(user.email, notice.title, body)
    return True
