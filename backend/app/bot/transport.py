"""One dispatcher implementation for the real bot and the in-process simulator."""

import logging
from time import perf_counter, time

from aiogram import Bot, Dispatcher
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import DefaultKeyBuilder
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import CallbackQuery, Message, Update, User
from aiohttp import ClientError

from app.bot.delivery import send
from app.bot.engine import Route, respond
from app.bot.state import Input
from app.core.config import settings
from app.core.errors import DomainError
from app.core.observability import log as record_event

log = logging.getLogger(__name__)
DIALOG_TTL = 3600


async def _process(
    bot: Bot, sender: User, event: Input, update_id: int, state: FSMContext, route: Route
) -> str:
    started = perf_counter()
    try:
        return await _dispatch(bot, sender, event, update_id, state, route)
    finally:
        record_event(
            "telegram.update",
            service="bot",
            request_id=f"tg-{bot.id}-{update_id}",
            org_id=route.org_id,
            mode="simulator" if route.simulated else "live",
            duration_ms=round((perf_counter() - started) * 1000, 1),
        )


async def _dispatch(
    bot: Bot, sender: User, event: Input, update_id: int, state: FSMContext, route: Route
) -> str:
    if sender.is_bot:
        return "guest"
    if not route.simulated and isinstance(state.storage, RedisStorage):
        bucket = f"orderflow:tg:rate:{route.org_id}:{bot.id}:{sender.id}:{int(time()) // 60}"
        async with state.storage.redis.pipeline(transaction=True) as pipe:
            pipe.incr(bucket)
            pipe.expire(bucket, 120)
            result = await pipe.execute()
        if result[0] > 45:
            if result[0] == 46:
                await send(bot, sender.id, "Слишком много запросов. Повторите через минуту.")
            return "guest"
    try:
        result_reply = await respond(
            route, bot, sender, event, update_id, await state.get_data(), await state.get_state()
        )
    except DomainError:
        await state.clear()
        await send(bot, sender.id, "Доступ закрыт. Обратитесь к администратору.")
        return "guest"

    if result_reply is None:
        if route.simulated:
            await send(bot, sender.id, "Запрос уже обработан. Отправьте /start для нового меню.")
        return "guest"
    await state.set_state(result_reply.dialog.screen.stage.value)
    await state.set_data(result_reply.model_dump(mode="json"))
    await send(bot, sender.id, result_reply.text, result_reply.keyboard)
    if not route.simulated:
        # A retry following a failed delivery can resend this reply without a second order.
        result_reply.pending = False
        await state.set_data(result_reply.model_dump(mode="json"))
    return result_reply.role


async def _message(
    message: Message, event_update: Update, bot: Bot, state: FSMContext, route: Route
) -> str:
    sender = message.from_user
    if not sender or message.chat.type != ChatType.PRIVATE or message.chat.id != sender.id:
        return "guest"
    photo = message.photo[-1] if message.photo else None
    event = Input(
        text=message.text or "",
        contact_phone=message.contact.phone_number if message.contact else "",
        contact_owner=message.contact.user_id if message.contact else None,
        photo_id=photo.file_id if photo else None,
        photo_size=photo.file_size if photo else None,
    )
    return await _process(bot, sender, event, event_update.update_id, state, route)


async def _callback(
    callback_query: CallbackQuery, event_update: Update, bot: Bot, state: FSMContext, route: Route
) -> str:
    msg = callback_query.message
    sender = callback_query.from_user
    if (
        not isinstance(msg, Message)
        or msg.chat.type != ChatType.PRIVATE
        or msg.chat.id != sender.id
        or not msg.from_user
        or msg.from_user.id != bot.id
        or not callback_query.data
    ):
        return "guest"
    try:
        await callback_query.answer()
    except (TimeoutError, ClientError, TelegramAPIError):
        log.warning("telegram.callback_ack_failed")
    event = Input(callback=callback_query.data)
    return await _process(bot, sender, event, event_update.update_id, state, route)


def dispatcher(route: Route) -> Dispatcher:
    prefix = f"orderflow:tg:{'sim' if route.simulated else 'live'}:{route.org_id}"
    storage = RedisStorage.from_url(
        settings.redis_url,
        key_builder=DefaultKeyBuilder(prefix=prefix, with_bot_id=True),
        data_ttl=DIALOG_TTL,
        state_ttl=DIALOG_TTL,
    )
    dp = Dispatcher(
        storage=storage,
        events_isolation=storage.create_isolation(
            lock_kwargs={"timeout": 150, "blocking_timeout": 15}
        ),
        route=route,
    )
    dp.message.register(_message)
    dp.callback_query.register(_callback)
    return dp
