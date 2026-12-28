"""Project actual order and customer records into the local CRM without external calls."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.config import settings
from app.core.errors import forbidden
from app.db.models import Customer, Equipment, Order

from .configuration import provider_name
from .service import manual_sync


async def seed(
    db: AsyncSession,
    actor: Actor,
    orders: list[Order],
    customers: list[Customer],
    equipment: list[Equipment],
) -> None:
    if settings.app_env not in {"test", "demo"} or not actor.org.demo:
        raise forbidden()
    if provider_name(actor.org) != "local":
        return
    recent = sorted(
        [order for order in orders if order.org_id == actor.org_id],
        key=lambda order: order.created_at,
        reverse=True,
    )[:20]
    for order in reversed(recent):
        job = await manual_sync(db, actor, order.id)
        if job.status != "completed":
            raise RuntimeError("Demo CRM sync failed")
