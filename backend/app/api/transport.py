import logging
import re
from time import perf_counter
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy.exc import DBAPIError, IntegrityError
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings
from app.core.errors import DomainError
from app.core.observability import LATENCY, REQUESTS, log
from app.core.security import digest, throttle

LIMIT = 12 * 1024 * 1024
MUTATE = {"POST", "PATCH", "PUT", "DELETE"}
PUBLIC_JSON = {
    "/api/v1/auth/" + key for key in ("login", "register", "forgot", "reset", "accept", "demo")
}


def failure(
    request: Request, status: int, code: str, message: str, details: Any = None
) -> JSONResponse:
    return JSONResponse(
        {
            "error": {"code": code, "message": message, "details": details},
            "request_id": getattr(request.state, "request_id", ""),
        },
        status_code=status,
    )


def handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain(request: Request, exc: DomainError) -> JSONResponse:
        return failure(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Never echo passwords or file contents from Pydantic's input/context.
        details = [
            {"field": ".".join(map(str, item["loc"]))[:128], "type": item["type"]}
            for item in exc.errors()[:20]
        ]
        return failure(request, 422, "validation", "Проверьте заполнение полей", details)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return failure(request, exc.status_code, "http_error", "Проверьте путь и формат запроса")

    @app.exception_handler(IntegrityError)
    async def integrity(request: Request, exc: IntegrityError) -> JSONResponse:
        return failure(request, 409, "constraint", "Проверьте уникальность и связи записи")

    @app.exception_handler(DBAPIError)
    async def db_error(request: Request, exc: DBAPIError) -> JSONResponse:
        code = getattr(exc.orig, "sqlstate", None)
        log("db.error", level=logging.ERROR, request_id=request.state.request_id, sqlstate=code)
        if code in {"40P01", "55P03", "40001"}:
            return failure(request, 409, "concurrency", "Данные заняты. Повторите операцию")
        return failure(request, 503, "database", "Хранилище временно недоступно")


class Transport:
    """Bound requests before parsing, including chunked uploads. Log only route templates."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = perf_counter()
        request = Request(scope, receive)
        rid = request.headers.get("x-request-id", "")
        request.state.request_id = rid if re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", rid) else uuid4().hex
        status = 0

        async def respond(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"].extend(
                    [
                        (b"x-request-id", request.state.request_id.encode()),
                        (b"x-content-type-options", b"nosniff"),
                        (b"cache-control", b"no-store"),
                        (b"referrer-policy", b"no-referrer"),
                    ]
                )
            await send(message)

        try:
            if request.url.path.startswith("/api/"):
                token = request.cookies.get("of_session", "")
                remote = request.client.host if request.client else "unknown"
                await throttle(
                    "http", digest(token) if token else remote, settings.max_requests_per_minute
                )
            if request.method in MUTATE:
                await self.validate(request)
                # Retain at most the configured limit. Replaying a bounded body prevents
                # downstream multipart parsers from spooling an unbounded chunk stream.
                chunks = bytearray()
                async for chunk in request.stream():
                    if len(chunks) + len(chunk) > LIMIT:
                        raise DomainError("too_large", "Превышен размер запроса", 413)
                    chunks.extend(chunk)
                consumed = False

                async def replay() -> Message:
                    nonlocal consumed
                    if consumed:
                        return await receive()
                    consumed = True
                    return {"type": "http.request", "body": bytes(chunks), "more_body": False}

                await self.app(scope, replay, respond)
            else:
                await self.app(scope, receive, respond)
        except DomainError as exc:
            await failure(request, exc.status, exc.code, exc.message)(scope, receive, respond)
        except RedisError:
            await failure(request, 503, "redis", "Сервис временно недоступен")(
                scope, receive, respond
            )
        except Exception as exc:
            log(
                "http.exception",
                level=logging.ERROR,
                request_id=request.state.request_id,
                error=type(exc).__name__,
            )
            if status:
                raise
            if settings.sentry_dsn:
                import sentry_sdk

                sentry_sdk.capture_exception(exc)
            if settings.app_env == "test":
                raise
            await failure(request, 500, "internal", "Внутренняя ошибка")(scope, receive, respond)
        finally:
            elapsed = perf_counter() - started
            route = getattr(scope.get("route"), "path", "unknown")
            actor = getattr(request.state, "actor", None)
            REQUESTS.labels(request.method, route, str(status or 500)).inc()
            LATENCY.labels(route).observe(elapsed)
            if not route.startswith("/health"):
                log(
                    "http.request",
                    request_id=request.state.request_id,
                    method=request.method,
                    route=route,
                    status=status or 500,
                    duration_ms=round(elapsed * 1000, 1),
                    org_id=getattr(actor, "org_id", None),
                    user_id=getattr(actor, "user_id", None),
                )

    async def validate(self, request: Request) -> None:
        size = request.headers.get("content-length", "0")
        if not size.isdecimal() or len(size) > 10 or int(size) > LIMIT:
            raise DomainError("too_large", "Превышен размер запроса", 413)
        origin = request.headers.get("origin", "")
        if (
            origin
            and origin != settings.app_url.rstrip("/")
            and request.url.path != "/api/v1/integrations/bitrix24/events"
        ):
            allowed = {
                "http://localhost:3000",
                "http://127.0.0.1:3000",
                "http://localhost:8000",
                "http://127.0.0.1:8000",
            }
            if settings.production or origin not in allowed:
                raise DomainError("origin", "Недопустимый источник запроса", 403)
        if request.url.path in PUBLIC_JSON:
            if request.headers.get("content-type", "").split(";")[0] != "application/json":
                raise DomainError("content_type", "Используйте JSON", 415)
            remote = request.client.host if request.client else "unknown"
            await throttle("auth", remote, 120 if not settings.production else 30)
