"""Authenticated integration status and a same-role, demo-only Telegram simulator."""

from typing import Literal

from aiogram.exceptions import TelegramAPIError
from aiohttp import ClientError
from fastapi import APIRouter
from pydantic import BaseModel
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.api.deps import Current
from app.bot.delivery import live_bot
from app.bot.simulator import SimulationInput, SimulationOutput, simulate
from app.core.access import Actor
from app.core.config import settings
from app.core.errors import missing

router = APIRouter(prefix="/telegram", tags=["telegram"])
type Mode = Literal["simulator", "polling", "webhook", "disabled"]


class Connection(BaseModel):
    enabled: bool
    configured: bool
    mode: Mode


class Check(BaseModel):
    ok: bool
    mode: Mode
    message: str


def _mode(actor: Actor) -> Mode:
    if not actor.can("telegram"):
        return "disabled"
    if (settings.demo and actor.org.demo) or settings.app_env == "test":
        return "simulator"
    if settings.telegram_org_id != actor.org_id or not settings.telegram_token:
        return "disabled"
    return "webhook" if settings.telegram_webhook_url else "polling"


@router.get("/status")
async def status(actor: Current) -> Connection:
    mode = _mode(actor)
    return Connection(enabled=actor.can("telegram"), mode=mode, configured=mode != "disabled")


@router.post("/test")
async def check(actor: Current) -> Check:
    actor.require("integrations")
    mode = _mode(actor)
    if mode == "disabled":
        return Check(ok=False, mode=mode, message="Telegram не настроен для этой организации.")
    if mode == "simulator":
        try:
            async with Redis.from_url(settings.redis_url, socket_timeout=3) as redis:
                await redis.execute_command("PING")
        except (RedisError, TimeoutError):
            return Check(ok=False, mode=mode, message="Хранилище диалогов недоступно.")
        return Check(ok=True, mode=mode, message="Симулятор доступен. Запросов в Telegram нет.")
    try:
        async with live_bot() as bot:
            await bot.get_me()
            info = await bot.get_webhook_info()
            if info.url != settings.telegram_webhook_url:
                return Check(ok=False, mode=mode, message="Проверьте режим получения событий.")
    except (TimeoutError, TelegramAPIError, ClientError, ValueError, RuntimeError):
        return Check(ok=False, mode=mode, message="Не удалось проверить подключение Telegram.")
    return Check(ok=True, mode=mode, message="Telegram принял токен и подтвердил настройки.")


@router.post("/simulate", response_model_exclude_none=True)
async def simulation(data: SimulationInput, actor: Current) -> SimulationOutput:
    actor.require("telegram")
    if _mode(actor) != "simulator":
        raise missing()
    return await simulate(actor, data)
