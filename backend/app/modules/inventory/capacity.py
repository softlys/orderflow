"""Inventory arithmetic for half-open intervals. Locks live in the caller's transaction."""

from collections import defaultdict
from datetime import date
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, conflict, missing
from app.db.base import utcnow
from app.db.models import Equipment, Organization, Reservation


def peak(intervals: list[tuple[date, date, int]]) -> int:
    """Combine boundaries before counting. Back-to-back bookings do not overlap."""
    changes: dict[date, int] = defaultdict(int)
    for start, end, quantity in intervals:
        changes[start] += quantity
        changes[end] -= quantity
    occupied = maximum = 0
    for day in sorted(changes):
        occupied += changes[day]
        maximum = max(maximum, occupied)
    return maximum


def physical(item: Equipment) -> int:
    return item.quantity - item.damaged if item.status == "available" else 0


async def equipment_rows(
    db: AsyncSession, org_id: UUID, ids: list[UUID], *, lock: bool = False
) -> dict[UUID, Equipment]:
    query = (
        select(Equipment)
        .where(Equipment.org_id == org_id, Equipment.id.in_(ids))
        .order_by(Equipment.id)
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    found = {row.id: row for row in await db.scalars(query)}
    if len(found) != len(set(ids)):
        raise missing()
    return found


async def loads(
    db: AsyncSession,
    org_id: UUID,
    ids: list[UUID],
    start: date,
    end: date,
    exclude: UUID | None = None,
) -> dict[UUID, int]:
    if start >= end:
        raise DomainError("invalid_period", "Период аренды должен быть не меньше суток", 422)
    if not ids:
        return {}
    org = await db.get_one(Organization, org_id)
    today = utcnow().astimezone(ZoneInfo(org.timezone)).date()
    # A overdue, unreturned item stays unavailable until a physical return is recorded.
    late = (Reservation.status == "issued") & (Reservation.end_date <= today)
    stmt = select(Reservation).where(
        Reservation.org_id == org_id,
        Reservation.equipment_id.in_(ids),
        Reservation.status.in_(("reserved", "issued")),
        Reservation.start_date < end,
        or_(Reservation.end_date > start, late),
    )
    if exclude:
        stmt = stmt.where(Reservation.order_id != exclude)
    grouped: dict[UUID, list[tuple[date, date, int]]] = defaultdict(list)
    for row in await db.scalars(stmt):
        due = end if row.status == "issued" and row.end_date <= today else min(end, row.end_date)
        grouped[row.equipment_id].append(
            (max(row.start_date, start), due, row.quantity - row.returned)
        )
    return {key: peak(intervals) for key, intervals in grouped.items()}


async def free_counts(
    db: AsyncSession,
    org_id: UUID,
    rows: list[Equipment],
    start: date,
    end: date,
    exclude: UUID | None = None,
) -> dict[UUID, int]:
    busy = await loads(db, org_id, [item.id for item in rows], start, end, exclude)
    return {item.id: max(0, physical(item) - busy.get(item.id, 0)) for item in rows}


async def availability(
    db: AsyncSession, org_id: UUID, equipment_id: UUID, start: date, end: date
) -> int:
    item = (await equipment_rows(db, org_id, [equipment_id]))[equipment_id]
    return (await free_counts(db, org_id, [item], start, end))[equipment_id]


async def ensure_capacity(
    db: AsyncSession,
    org_id: UUID,
    quantities: dict[UUID, int],
    start: date,
    end: date,
    *,
    exclude: UUID | None = None,
) -> dict[UUID, Equipment]:
    rows = await equipment_rows(db, org_id, list(quantities), lock=True)
    free = await free_counts(db, org_id, list(rows.values()), start, end, exclude)
    for key, qty in quantities.items():
        if qty > free[key]:
            raise conflict(f"{rows[key].name} — доступно {free[key]} на выбранные даты")
    return rows
