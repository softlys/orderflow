from hmac import compare_digest

from fastapi import APIRouter, Header, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DB
from app.core.config import settings
from app.core.errors import DomainError, forbidden
from app.core.observability import IMPORTS, JOBS, QUEUE
from app.db.models import OutboxEvent
from app.modules.imports.models import ImportRow

router = APIRouter(tags=["Operations"])


@router.get("/health")
@router.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
async def ready(db: DB) -> dict[str, str]:
    try:
        version = await db.scalar(text("SELECT version_num FROM alembic_version"))
        async with Redis.from_url(
            settings.redis_url, socket_timeout=2, socket_connect_timeout=2
        ) as redis:
            if not version or not await redis.execute_command("PING"):
                raise DomainError("unavailable", "Сервис не готов", 503)
    except (RedisError, SQLAlchemyError, OSError) as exc:
        raise DomainError("unavailable", "Сервис не готов", 503) from exc
    return {"status": "ready", "postgres": "ok", "redis": "ok"}


@router.get("/metrics", include_in_schema=False)
async def metrics(db: DB, authorization: str = Header(default="")) -> Response:
    if settings.metrics_token and not compare_digest(
        authorization.encode(), f"Bearer {settings.metrics_token}".encode()
    ):
        raise forbidden()
    for gauge in (QUEUE, JOBS, IMPORTS):
        gauge.clear()
    for kind, status, count in await db.execute(
        select(OutboxEvent.kind, OutboxEvent.status, func.count()).group_by(
            OutboxEvent.kind, OutboxEvent.status
        )
    ):
        JOBS.labels(kind, status).set(count)
        QUEUE.labels(status).inc(count)
    for status, count in await db.execute(
        select(ImportRow.status, func.count()).group_by(ImportRow.status)
    ):
        IMPORTS.labels(status).set(count)
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
