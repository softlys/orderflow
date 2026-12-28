from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import health
from app.api.transport import Transport, handlers
from app.bot import api as bot
from app.core.config import settings
from app.core.observability import configure_sentry
from app.db.registry import Base
from app.db.session import engine
from app.modules.activity import api as activity
from app.modules.analytics import api as analytics
from app.modules.auth import api as auth
from app.modules.crm import api as crm
from app.modules.customers import api as customers
from app.modules.employees import api as employees
from app.modules.exports import api as exports
from app.modules.imports import api as imports
from app.modules.inventory import api as inventory
from app.modules.leads import api as leads
from app.modules.orders import api as orders
from app.modules.settings import api as preferences
from app.modules.tasks import api as tasks


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    configure_sentry(settings.sentry_dsn, "api")
    try:
        yield
    finally:
        await engine.dispose()


def create_app() -> FastAPI:
    Base.registry.configure()
    api = FastAPI(
        title="OrderFlow",
        version="1.0.0",
        lifespan=lifespan,
        description="Order management, rentals and business automation",
        openapi_url=None if settings.production else "/openapi.json",
    )
    api.add_middleware(Transport)
    handlers(api)
    api.include_router(health.router)
    for module in (
        exports,
        preferences,
        bot,
        analytics,
        activity,
        employees,
        crm,
        tasks,
        orders,
        leads,
        imports,
        inventory,
        customers,
        auth,
    ):
        api.include_router(module.router, prefix="/api/v1")
    return api


app = create_app()
