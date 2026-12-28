from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.errors import missing
from app.core.schemas import Filters
from app.db.base import TenantEntity


async def scoped_get[T: TenantEntity](
    db: AsyncSession, model: type[T], org_id: UUID, resource_id: UUID, *, lock: bool = False
) -> T:
    query = select(model).where(model.org_id == org_id, model.id == resource_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    obj = await db.scalar(query)
    if obj is None:
        raise missing()
    return obj


def search(q: str, *columns: Any) -> ColumnElement[bool]:
    value = q.strip().replace("/", "//").replace("%", "/%").replace("_", "/_")
    return or_(*(col.collate("und-x-icu").ilike(f"%{value}%", escape="/") for col in columns))


def ordered[T](query: Select[T], model: Any, f: Filters, allowed: str) -> Select[T]:
    col = getattr(model, f.sort) if f.sort in allowed.split() else model.created_at
    return query.order_by(
        (col.asc() if f.direction == "asc" else col.desc()).nulls_last(), model.id
    )


async def page[T](db: AsyncSession, query: Select[T], f: Filters) -> tuple[list[T], int]:
    total = await db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    return list(await db.scalars(query.offset(f.offset).limit(f.size))), total


def utc_bounds(start: date, end: date, zone: str) -> tuple[datetime, datetime]:
    tz = ZoneInfo(zone)
    return (
        datetime.combine(start, time.min, tz).astimezone(UTC),
        datetime.combine(end + timedelta(days=1), time.min, tz).astimezone(UTC),
    )
