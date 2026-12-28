from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import DB, Current
from app.core.schemas import Data, Filters
from app.modules.employees import service

router = APIRouter(prefix="/employees", tags=["Team"])


@router.get("")
async def employees(db: DB, actor: Current, f: Annotated[Filters, Query()]) -> Data:
    return await service.team(db, actor, f)


@router.get("/{member_id}")
async def employee(db: DB, actor: Current, member_id: UUID) -> Data:
    return await service.employee_detail(db, actor, member_id)


@router.patch("/{member_id}")
async def edit(db: DB, actor: Current, member_id: UUID, data: service.EmployeeEdit) -> Data:
    await service.edit(db, actor, member_id, data)
    return await service.employee_detail(db, actor, member_id)
