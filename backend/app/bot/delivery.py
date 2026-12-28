"""Telegram network operations are isolated from receipts and business logic."""

from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardMarkup, LinkPreviewOptions
from aiogram.utils.token import TokenValidationError
from aiohttp import ClientError

from app.core.config import settings


def live_bot() -> Bot:
    if settings.demo or not settings.telegram_token or not settings.telegram_org_id:
        raise RuntimeError("Telegram is not configured for this environment")
    try:
        return Bot(settings.telegram_token, session=AiohttpSession(timeout=12))
    except TokenValidationError:
        raise RuntimeError("Invalid Telegram configuration") from None


async def send(
    bot: Bot, chat_id: int, text: str, keyboard: InlineKeyboardMarkup | None = None
) -> None:
    plain = text.encode("utf-16-le")[:8192].decode("utf-16-le", errors="ignore")
    await bot.send_message(
        chat_id,
        plain,
        parse_mode=None,
        reply_markup=keyboard,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def send_message(telegram_id: int, text: str) -> None:
    """Outbox delivery. The worker checks organization and current channel preferences."""
    if not 0 < telegram_id < 2**52:
        raise ValueError("Invalid Telegram recipient")
    try:
        async with live_bot() as bot:
            await send(bot, telegram_id, text)
    except (TimeoutError, TelegramAPIError, ClientError, ValueError):
        # A transport exception may include the bot API URL, which contains a token.
        raise RuntimeError("Telegram notification delivery failed") from None
