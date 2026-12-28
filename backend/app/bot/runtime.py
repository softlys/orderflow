"""Production consumes authenticated webhooks. Local polling never replaces an active webhook."""

import asyncio
import json
import logging
import re
from datetime import UTC, datetime
from hmac import compare_digest
from urllib.parse import urlsplit

import uvicorn
from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramForbiddenError
from aiogram.types import Update
from fastapi import FastAPI, Request, Response
from pydantic import ValidationError

from app.bot.delivery import live_bot
from app.bot.engine import Route
from app.bot.transport import dispatcher
from app.core.config import settings
from app.db.session import engine

log = logging.getLogger(__name__)
WEBHOOK_PATH = "/telegram/webhook"
MAX_UPDATE = 256 * 1024
ALLOWED = ["message", "callback_query"]


class SafeLog(logging.Formatter):
    """Keep process telemetry without Bot API URLs, message bodies or chat identifiers."""

    def format(self, record: logging.LogRecord) -> str:
        event = str(record.msg) if record.name.startswith("app.bot") else record.name
        return json.dumps(
            {
                "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
                "service": "bot",
                "level": record.levelname,
                "event": event,
                "org_id": str(settings.telegram_org_id) if settings.telegram_org_id else None,
                "error": record.exc_info[0].__name__
                if record.exc_info and record.exc_info[0]
                else None,
            }
        )


def validate_webhook(url: str, secret: str) -> None:
    target = urlsplit(url)
    if (
        target.scheme != "https"
        or not target.hostname
        or target.port not in {None, 443, 8443, 80, 88}
        or target.path != WEBHOOK_PATH
        or target.query
        or target.fragment
        or target.username is not None
        or not re.fullmatch(r"[a-zA-Z0-9_-]{32,256}", secret)
        or len(set(secret)) < 10
    ):
        raise ValueError("Check TELEGRAM_WEBHOOK_URL and TELEGRAM_WEBHOOK_SECRET")


def webhook(bot: Bot, dp: Dispatcher, secret: str) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)

    @app.get("/health/live")
    async def live() -> Response:
        return Response(status_code=204)

    @app.post(WEBHOOK_PATH)
    async def receive(request: Request) -> Response:
        headers = request.headers.getlist("X-Telegram-Bot-Api-Secret-Token")
        if (
            not secret
            or len(headers) != 1
            or not compare_digest(secret.encode(), headers[0].encode())
        ):
            return Response(status_code=403)
        if (
            request.headers.get("content-type", "").split(";")[0].strip().lower()
            != "application/json"
        ):
            return Response(status_code=415)
        body = bytearray()
        async for part in request.stream():
            if len(body) + len(part) > MAX_UPDATE:
                return Response(status_code=413)
            body.extend(part)
        try:
            update = Update.model_validate_json(body, context={"bot": bot})
        except ValidationError:
            return Response(status_code=400)
        try:
            await dp.feed_update(bot, update)
        except TelegramForbiddenError:
            log.warning("telegram.recipient_unreachable")
        except Exception:
            # Leave retry decisions to Telegram. SafeLog records only the exception type.
            log.exception("telegram.update_failed")
            return Response(status_code=503)
        return Response(status_code=200)

    return app


async def run() -> None:
    if settings.demo or not settings.telegram_token:
        log.info("telegram.not_configured")
        return
    if not settings.telegram_org_id:
        raise ValueError("Set TELEGRAM_ORG_ID")
    if settings.production or settings.telegram_webhook_url:
        validate_webhook(settings.telegram_webhook_url, settings.telegram_webhook_secret)

    dp = dispatcher(Route(settings.telegram_org_id))
    try:
        async with live_bot() as bot:
            if settings.telegram_webhook_url:
                await bot.set_webhook(
                    url=settings.telegram_webhook_url,
                    secret_token=settings.telegram_webhook_secret,
                    allowed_updates=ALLOWED,
                    drop_pending_updates=False,
                    max_connections=12,
                )
                app = webhook(bot, dp, settings.telegram_webhook_secret)
                server = uvicorn.Server(
                    uvicorn.Config(
                        app,
                        host="0.0.0.0",
                        port=8081,
                        access_log=False,
                        log_config=None,
                        timeout_graceful_shutdown=30,
                    )
                )
                await dp.emit_startup(bot=bot)
                try:
                    await server.serve()
                finally:
                    await dp.emit_shutdown(bot=bot)
            else:
                if (await bot.get_webhook_info()).url:
                    raise RuntimeError("Use a development bot without an active webhook")
                await dp.start_polling(
                    bot,
                    allowed_updates=ALLOWED,
                    close_bot_session=False,
                    tasks_concurrency_limit=12,
                )
    finally:
        await dp.storage.close()
        await engine.dispose()


def main() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(SafeLog())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        log.info("telegram.stopped")
    except Exception:
        log.exception("telegram.start_failed")
        raise SystemExit(1) from None
