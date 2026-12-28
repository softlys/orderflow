from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import DB, Current
from app.core.access import MANAGERS
from app.core.errors import forbidden
from app.core.events import audit
from app.core.schemas import Data, Filters, fields
from app.db.models import Category, Equipment, Movement, Order, Reservation
from app.db.query import scoped_get
from app.modules.inventory import service
from app.modules.inventory.schemas import CategoryInput, EquipmentInput, Repair

router = APIRouter(tags=["Inventory"])


@router.get("/categories")
async def categories(db: DB, actor: Current) -> list[Data]:
    actor.require("equipment.read")
    return [
        fields(r, "id name")
        for r in await db.scalars(
            select(Category).where(Category.org_id == actor.org_id).order_by(Category.name)
        )
    ]


@router.post("/categories", status_code=201)
async def category(db: DB, actor: Current, data: CategoryInput) -> Data:
    actor.require("equipment.write")
    row = await service.ensure_category(db, actor.org_id, data.name)
    await audit(db, actor, "category.saved", "category", row.id)
    return fields(row, "id name")


@router.get("/equipment")
async def equipment(db: DB, actor: Current, f: Annotated[Filters, Query()]) -> Data:
    return await service.list_equipment(db, actor, f)


@router.post("/equipment", status_code=201)
async def create(db: DB, actor: Current, data: EquipmentInput) -> Data:
    row = await service.create_equipment(db, actor, data)
    return await service.equipment_detail(db, actor, row.id)


@router.get("/equipment/{equipment_id}")
async def detail(db: DB, actor: Current, equipment_id: UUID) -> Data:
    return await service.equipment_detail(db, actor, equipment_id)


@router.put("/equipment/{equipment_id}")
async def update(db: DB, actor: Current, equipment_id: UUID, data: EquipmentInput) -> Data:
    row = await service.update_equipment(db, actor, equipment_id, data)
    return await service.equipment_detail(db, actor, row.id)


@router.get("/equipment/{equipment_id}/availability")
async def capacity(db: DB, actor: Current, equipment_id: UUID, start: date, end: date) -> Data:
    row = await service.equipment_detail(db, actor, equipment_id)
    free = await service.availability(db, actor.org_id, equipment_id, start, end)
    return dict(available=free, quantity=row["quantity"])


@router.post("/equipment/{equipment_id}/service")
async def repair(db: DB, actor: Current, equipment_id: UUID, data: Repair) -> Data:
    row = await service.repair(db, actor, equipment_id, data.quantity, data.note)
    return await service.equipment_detail(db, actor, row.id)


@router.get("/equipment/{equipment_id}/movements")
async def movements(db: DB, actor: Current, equipment_id: UUID) -> list[Data]:
    actor.require("equipment.write")
    await scoped_get(db, Equipment, actor.org_id, equipment_id)
    query = select(Movement).where(
        Movement.org_id == actor.org_id, Movement.equipment_id == equipment_id
    )
    return [
        fields(r, "id created_at kind quantity note order_id")
        for r in await db.scalars(query.order_by(Movement.created_at.desc()).limit(500))
    ]


@router.get("/reservations")
async def reservations(
    db: DB,
    actor: Current,
    equipment_id: UUID | None = None,
    start: date | None = None,
    end: date | None = None,
) -> list[Data]:
    if actor.role == "customer":
        raise forbidden()
    stmt = (
        select(Reservation, Order.number, Equipment.name)
        .join(Order, Order.id == Reservation.order_id)
        .join(Equipment, Equipment.id == Reservation.equipment_id)
        .where(
            Reservation.org_id == actor.org_id,
            Order.org_id == actor.org_id,
            Equipment.org_id == actor.org_id,
        )
    )
    if actor.role not in MANAGERS:
        stmt = stmt.where(Order.assignee_id == actor.member_id)
    if equipment_id:
        stmt = stmt.where(Reservation.equipment_id == equipment_id)
    if start:
        stmt = stmt.where(Reservation.end_date > start)
    if end:
        stmt = stmt.where(Reservation.start_date <= end)
    return [
        dict(
            **fields(row, "id order_id equipment_id start_date end_date quantity returned status"),
            number=number,
            name=name,
        )
        for row, number, name in await db.execute(
            stmt.order_by(Reservation.start_date.desc()).limit(2000)
        )
    ]
