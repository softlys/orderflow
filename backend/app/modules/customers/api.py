from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import DB, Current
from app.core.errors import missing
from app.core.events import audit
from app.core.schemas import Data, Filters
from app.db.models import Customer
from app.modules.customers import service
from app.modules.customers.schemas import Bulk, CustomerInput, Merge

router = APIRouter(prefix="/customers", tags=["Customers"])


@router.get("")
async def customers(db: DB, actor: Current, f: Annotated[Filters, Query()]) -> Data:
    return await service.list_customers(db, actor, f)


@router.post("", status_code=201)
async def create(db: DB, actor: Current, data: CustomerInput) -> Data:
    row = await service.create_customer(db, actor, data)
    return await service.customer_detail(db, actor, row.id)


@router.post("/bulk")
async def bulk(db: DB, actor: Current, data: Bulk) -> Data:
    actor.require("customers.write")
    rows = list(
        await db.scalars(
            select(Customer)
            .where(
                Customer.org_id == actor.org_id,
                Customer.id.in_(data.ids),
                Customer.merged_into.is_(None),
            )
            .order_by(Customer.id)
            .with_for_update()
        )
    )
    if len(rows) != len(set(data.ids)):
        raise missing()
    for customer in rows:
        customer.status = data.status
        await audit(db, actor, "customer.status", "customer", customer.id, {"status": data.status})
    return {"count": len(rows)}


@router.get("/{customer_id}")
async def detail(db: DB, actor: Current, customer_id: UUID) -> Data:
    return await service.customer_detail(db, actor, customer_id)


@router.put("/{customer_id}")
async def update(db: DB, actor: Current, customer_id: UUID, data: CustomerInput) -> Data:
    row = await service.update_customer(db, actor, customer_id, data)
    return await service.customer_detail(db, actor, row.id)


@router.get("/{customer_id}/duplicates")
async def matches(db: DB, actor: Current, customer_id: UUID) -> list[Data]:
    return await service.duplicates(db, actor, customer_id)


@router.post("/{customer_id}/merge")
async def merge(db: DB, actor: Current, customer_id: UUID, data: Merge) -> Data:
    row = await service.merge(db, actor, customer_id, data.duplicate_id)
    return await service.customer_detail(db, actor, row.id)
