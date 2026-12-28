"""Resolve the caller and atomically claim each Telegram update before mutation."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, User
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.context import Chat, InvalidInput, identity
from app.bot.conversation import converse, render
from app.bot.models import TelegramReceipt
from app.bot.state import Dialog, Input, View
from app.core.access import Actor, get_actor
from app.core.errors import DomainError, forbidden
from app.db.models import Membership, Organization
from app.db.session import Session


@dataclass(frozen=True, slots=True)
class Route:
    org_id: UUID
    simulator_member: UUID | None = None
    as_customer: bool = False
    simulation_id: UUID | None = None

    @property
    def simulated(self) -> bool:
        return self.simulator_member is not None

    def event_id(self, sender: User, update_id: int) -> str:
        if self.simulated:
            return f"sim:{sender.id}:{self.simulation_id}"
        return str(update_id)


class Reply(BaseModel):
    event_id: str
    role: str
    text: str
    keyboard: InlineKeyboardMarkup | None
    dialog: Dialog
    pending: bool = True


async def _member(db: AsyncSession, route: Route, sender: User) -> Actor | None:
    if route.simulator_member is not None:
        principal = await get_actor(db, route.org_id, route.simulator_member)
        principal.require("telegram")
        if not route.as_customer:
            return principal

    member_id = await db.scalar(
        select(Membership.id).where(
            Membership.org_id == route.org_id,
            Membership.telegram_id == sender.id,
        )
    )
    if not member_id:
        return None
    actor = await get_actor(db, route.org_id, member_id)
    actor.require("telegram")
    if route.as_customer and actor.role != "customer":
        raise forbidden()
    return actor


async def _claim(db: AsyncSession, route: Route, bot_id: int, event_id: str) -> bool:
    row = await db.scalar(
        insert(TelegramReceipt)
        .values(org_id=route.org_id, bot_id=bot_id, event_id=event_id)
        .on_conflict_do_nothing(constraint="uq_telegram_receipt")
        .returning(TelegramReceipt.id)
    )
    return row is not None


def _restore(data: dict[str, Any], actor: Actor | None, state: str | None) -> Reply | None:
    if not data:
        return None
    try:
        reply = Reply.model_validate(data)
    except ValidationError:
        return None
    if reply.dialog.identity != identity(actor) or reply.dialog.screen.stage.value != state:
        return None
    return reply


async def _step(chat: Chat) -> View:
    original = chat.d.model_copy(deep=True)
    caller = chat.actor
    try:
        async with chat.db.begin_nested():
            view = await converse(chat)
            await chat.db.flush()
            return view
    except InvalidInput as exc:
        chat.d, chat.actor, chat.notice = original, caller, str(exc)
        try:
            return await render(chat)
        except (InvalidInput, DomainError, ValidationError):
            # The row or actor visible in the previous screen is no longer available.
            chat.d.home()
    except DomainError as exc:
        chat.d, chat.actor = original, caller
        chat.d.home()
        chat.notice = chat.t(exc.message, "This action is unavailable. Reopen the record.")
    except ValidationError:
        chat.d, chat.actor = original, caller
        chat.d.home()
        chat.notice = chat.t("Проверьте данные и повторите.", "Check your input and try again.")
    return await render(chat)


async def respond(
    route: Route,
    bot: Bot,
    sender: User,
    event: Input,
    update_id: int,
    data: dict[str, Any],
    state: str | None,
) -> Reply | None:
    event_id = route.event_id(sender, update_id)
    async with Session.begin() as db:
        org = await db.get(Organization, route.org_id)
        if not org or not org.features.get("telegram") or (org.demo and not route.simulated):
            raise forbidden()
        actor = await _member(db, route, sender)
        previous = _restore(data, actor, state)
        first = await _claim(db, route, bot.id, event_id)
        if not first:
            # Never replay a stale screen, or a reply under a previous membership.
            if previous and previous.event_id == event_id and (route.simulated or previous.pending):
                return previous
            return None

        dialog = previous.dialog if previous else Dialog(identity=identity(actor))
        chat = Chat(db, org, actor, dialog, event, bot, sender, event_id, route.simulated)
        view = await _step(chat)
        role = chat.actor.role if chat.actor else "guest"
        return Reply(
            event_id=event_id, role=role, text=view.text, keyboard=view.keyboard, dialog=chat.d
        )
