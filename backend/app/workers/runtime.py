"""CLI and graceful lifetime management shared by the two background processes."""

import argparse
import asyncio
import logging
import signal
from collections.abc import Awaitable, Callable
from time import monotonic

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.observability import configure_sentry, log
from app.db.registry import Base
from app.db.session import engine


async def heartbeat(service: str, *, check: bool = False) -> bool:
    key = f"orderflow:{settings.app_env}:heartbeat:{service}"
    try:
        async with Redis.from_url(
            settings.redis_url, socket_timeout=2, socket_connect_timeout=2
        ) as redis:
            if check:
                return bool(await redis.exists(key))
            await redis.set(key, "ok", ex=180)
            return True
    except RedisError:
        log("heartbeat.error", level=logging.WARNING, service=service)
        return False


async def serve(service: str, step: Callable[[], Awaitable[int]], interval: float) -> None:
    parser = argparse.ArgumentParser(description=f"OrderFlow {service}")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", help="Run a single unit of work and exit")
    mode.add_argument("--healthcheck", action="store_true", help="Check recent Redis heartbeat")
    args = parser.parse_args()
    if args.healthcheck:
        if not await heartbeat(service, check=True):
            raise SystemExit(1)
        return

    configure_sentry(settings.sentry_dsn, service)
    Base.registry.configure()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(signum, stop.set)
        except NotImplementedError:
            signal.signal(signum, lambda *_: loop.call_soon_threadsafe(stop.set))
    last_pulse = -100.0
    log("service.start", service=service)
    try:
        while not stop.is_set():
            try:
                work = await step()
                if monotonic() - last_pulse >= 20:
                    await heartbeat(service)
                    last_pulse = monotonic()
            except Exception as exc:
                log("service.error", level=logging.ERROR, service=service, error=type(exc).__name__)
                if args.once:
                    raise SystemExit(1) from None
                work = 0
            if args.once:
                return
            if work and service == "worker":
                continue
            try:
                await asyncio.wait_for(stop.wait(), timeout=interval)
            except TimeoutError:
                continue
    finally:
        await engine.dispose()
        log("service.stop", service=service)
