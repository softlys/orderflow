from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.errors import conflict, missing
from app.core.events import audit
from app.core.schemas import Data, Filters, fields
from app.db.models import Category, Equipment, Movement
from app.db.query import ordered, page, scoped_get, search
from app.modules.inventory.capacity import availability, free_counts, loads, physical
from app.modules.inventory.schemas import EquipmentInput

__all__ = [
    "availability",
    "create_equipment",
    "update_equipment",
    "equipment_detail",
    "list_equipment",
    "query",
    "summaries",
    "repair",
    "ensure_category",
    "movement",
]

EQUIPMENT_FIELDS = "id name sku category_id quantity damaged daily_rate weekly_rate deposit description location serial_number image_url specs last_service status created_at updated_at"


async def ensure_category(db: AsyncSession, org_id: UUID, name: str) -> Category:
    await db.execute(
        insert(Category)
        .values(org_id=org_id, name=name)
        .on_conflict_do_nothing(index_elements=["org_id", "name"])
    )
    return (
        await db.scalars(select(Category).where(Category.org_id == org_id, Category.name == name))
    ).one()


def movement(
    db: AsyncSession,
    item: Equipment,
    kind: str,
    quantity: int,
    note: str = "",
    order_id: UUID | None = None,
) -> None:
    db.add(
        Movement(
            org_id=item.org_id,
            equipment_id=item.id,
            kind=kind,
            quantity=quantity,
            note=note,
            order_id=order_id,
        )
    )


async def create_equipment(db: AsyncSession, actor: Actor, data: EquipmentInput) -> Equipment:
    actor.require("equipment.write")
    category = await ensure_category(db, actor.org_id, data.category)
    item = Equipment(
        org_id=actor.org_id, category_id=category.id, **data.model_dump(exclude={"category"})
    )
    db.add(item)
    await db.flush()
    movement(db, item, "stock", item.quantity)
    await audit(db, actor, "equipment.created", "equipment", item.id, {"sku": item.sku})
    return item


async def update_equipment(
    db: AsyncSession, actor: Actor, equipment_id: UUID, data: EquipmentInput
) -> Equipment:
    actor.require("equipment.write")
    row = await scoped_get(db, Equipment, actor.org_id, equipment_id, lock=True)
    if data.quantity < row.damaged:
        raise conflict("Сначала оформите ремонт повреждённого оборудования")
    old_qty, old_status = row.quantity, row.status
    category = await ensure_category(db, actor.org_id, data.category)
    row.category_id = category.id
    for field, value in data.model_dump(exclude={"category"}).items():
        setattr(row, field, value)
    if data.quantity != old_qty or data.status != old_status:
        needed = (await loads(db, actor.org_id, [row.id], date.min, date.max)).get(row.id, 0)
        if needed > physical(row):
            raise conflict("Невозможно сократить остаток ниже объёма действующих бронирований")
        movement(
            db, row, "stock" if data.status == old_status else data.status, row.quantity - old_qty
        )
    await audit(
        db,
        actor,
        "equipment.updated",
        "equipment",
        row.id,
        {"quantity": row.quantity, "status": row.status},
    )
    await db.flush()
    return row


async def repair(
    db: AsyncSession, actor: Actor, equipment_id: UUID, quantity: int, note: str
) -> Equipment:
    actor.require("equipment.write")
    row = await scoped_get(db, Equipment, actor.org_id, equipment_id, lock=True)
    if not 0 < quantity <= row.damaged:
        raise conflict("Укажите фактическое количество повреждённых единиц")
    row.damaged -= quantity
    row.last_service = actor.today
    movement(db, row, "repaired", quantity, note)
    await audit(db, actor, "equipment.repaired", "equipment", row.id, {"quantity": quantity})
    await db.flush()
    return row


def query(actor: Actor, f: Filters) -> Select[Equipment]:
    actor.require("equipment.read")
    stmt = select(Equipment).where(Equipment.org_id == actor.org_id)
    if actor.role == "customer":
        stmt = stmt.where(Equipment.status == "available")
    if f.q:
        stmt = stmt.where(
            search(f.q, Equipment.name, Equipment.sku, Equipment.location, Equipment.serial_number)
        )
    if f.status:
        stmt = stmt.where(Equipment.status == f.status)
    if f.category_id:
        stmt = stmt.where(Equipment.category_id == f.category_id)
    return ordered(
        stmt,
        Equipment,
        f,
        "created_at name quantity sku daily_rate weekly_rate deposit status location",
    )


async def summaries(
    db: AsyncSession, actor: Actor, rows: list[Equipment], f: Filters
) -> list[Data]:
    if not rows:
        return []
    start = f.start or actor.today
    end = f.end or start + timedelta(days=1)
    free = await free_counts(db, actor.org_id, rows, start, end)
    categories = {
        cid: name
        for cid, name in await db.execute(
            select(Category.id, Category.name).where(
                Category.org_id == actor.org_id, Category.id.in_([r.category_id for r in rows])
            )
        )
    }
    records = []
    for row in rows:
        item = fields(row, EQUIPMENT_FIELDS)
        if actor.role == "customer":
            item.update(location="", serial_number=None, last_service=None, damaged=0)
        records.append(dict(**item, category=categories[row.category_id], available=free[row.id]))
    return records


async def list_equipment(db: AsyncSession, actor: Actor, f: Filters) -> Data:
    stmt = query(actor, f)
    if f.available_only:
        candidates = list(await db.scalars(stmt.where(Equipment.status == "available")))
        start = f.start or actor.today
        free = await free_counts(
            db, actor.org_id, candidates, start, f.end or start + timedelta(days=1)
        )
        available = [item for item in candidates if free[item.id] > 0]
        rows, total = available[f.offset : f.offset + f.size], len(available)
    else:
        rows, total = await page(db, stmt, f)
    return f.result(await summaries(db, actor, rows, f), total)


async def equipment_detail(db: AsyncSession, actor: Actor, equipment_id: UUID) -> Data:
    actor.require("equipment.read")
    row = await scoped_get(db, Equipment, actor.org_id, equipment_id)
    if actor.role == "customer" and row.status != "available":
        raise missing()
    return (await summaries(db, actor, [row], Filters()))[0]
