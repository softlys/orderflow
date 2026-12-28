"""A single update has one transaction and one freshly resolved identity."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.types import User
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.locale import Copy
from app.bot.state import Dialog, Input
from app.core.access import Actor
from app.core.errors import DomainError
from app.db.base import utcnow
from app.db.models import Organization

PAGE_SIZE = 6


class InvalidInput(Exception):
    """The user can retry in the same scene without saving any changes."""


def identity(actor: Actor | None) -> str:
    if actor is None:
        return "guest"
    return f"{actor.org_id}:{actor.member_id}:{actor.role}:{actor.customer_id}"


@dataclass(slots=True)
class Chat:
    db: AsyncSession
    org: Organization
    actor: Actor | None
    d: Dialog
    event: Input
    bot: Bot
    sender: User
    event_id: str
    simulated: bool
    notice: str = ""

    @property
    def t(self) -> Copy:
        return self.d.t

    @property
    def member(self) -> Actor:
        if self.actor is None:
            raise DomainError("registration_required", "Зарегистрируйтесь через /start.", 403)
        return self.actor

    @property
    def customer_id(self) -> UUID:
        if self.member.role != "customer" or self.member.customer_id is None:
            raise DomainError("customer_required", "Нужен профиль клиента.", 403)
        return self.member.customer_id

    @property
    def manager(self) -> bool:
        return self.member.can("orders.write")

    @property
    def today(self) -> date:
        return utcnow().astimezone(ZoneInfo(self.org.timezone)).date()

    @property
    def offset(self) -> int:
        return self.d.screen.page * PAGE_SIZE

    def text(self, minimum: int, maximum: int) -> str:
        value = self.event.text.strip()
        if not minimum <= len(value) <= maximum or "\x00" in value:
            raise InvalidInput(
                self.t(
                    f"Введите текст длиной от {minimum} до {maximum} символов.",
                    f"Enter {minimum} to {maximum} characters.",
                )
            )
        return value
