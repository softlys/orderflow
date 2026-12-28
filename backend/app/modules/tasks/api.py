from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import DB, Current
from app.core.schemas import Data, Filters, Transition
from app.modules.tasks import service
from app.modules.tasks.schemas import Checklist, EditTask, TaskInput

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.get("")
async def tasks(db: DB, actor: Current, f: Annotated[Filters, Query()]) -> Data:
    return await service.list_tasks(db, actor, f)


@router.get("/{task_id}")
async def detail(db: DB, actor: Current, task_id: UUID) -> Data:
    return await service.task_detail(db, actor, task_id)


@router.post("", status_code=201)
async def create(db: DB, actor: Current, data: TaskInput) -> Data:
    task = await service.save_task(db, actor, data)
    return await service.task_detail(db, actor, task.id)


@router.put("/{task_id}")
async def edit(db: DB, actor: Current, task_id: UUID, data: EditTask) -> Data:
    task = await service.save_task(db, actor, data, task_id, data.version)
    return await service.task_detail(db, actor, task.id)


@router.post("/{task_id}/transition")
async def transition(db: DB, actor: Current, task_id: UUID, data: Transition) -> Data:
    task = await service.change_task(db, actor, task_id, data.status, data.version)
    return await service.task_detail(db, actor, task.id)


@router.patch("/{task_id}/checklist")
async def checklist(db: DB, actor: Current, task_id: UUID, data: Checklist) -> Data:
    task = await service.update_checklist(
        db, actor, task_id, [x.model_dump() for x in data.checklist], data.version
    )
    return await service.task_detail(db, actor, task.id)
