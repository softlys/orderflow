from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor, active_member
from app.core.errors import check_version, conflict, forbidden, missing
from app.core.events import audit, notify, notify_managers
from app.core.schemas import Data, Filters, fields
from app.db.base import utcnow
from app.db.models import Membership, Order, Task, User
from app.db.query import ordered, page, search, utc_bounds
from app.modules.orders.policy import CLOSED, get_order
from app.modules.tasks.schemas import Checklist, TaskInput

TASK_CLOSED = ("done", "cancelled")
TASK_FIELDS = "id title description order_id assignee_id priority deadline checklist status created_at completed_at updated_at rework version"
FLOW = {
    "new": ("accepted", "cancelled"),
    "accepted": ("in_progress", "cancelled"),
    "in_progress": ("review", "cancelled"),
    "review": ("done", "rework", "cancelled"),
    "rework": ("in_progress", "cancelled"),
    "done": ("rework",),
    "cancelled": (),
}


def transitions(actor: Actor, task: Task) -> list[str]:
    return [
        step
        for step in FLOW[task.status]
        if actor.can("tasks.write")
        or (task.assignee_id == actor.member_id and step in ("accepted", "in_progress", "review"))
    ]


def visible(actor: Actor) -> Select[Task]:
    actor.require("tasks.read")
    stmt = select(Task).where(Task.org_id == actor.org_id)
    if not actor.can("tasks.write"):
        stmt = stmt.where(Task.assignee_id == actor.member_id)
    return stmt


async def get_task(db: AsyncSession, actor: Actor, task_id: UUID, *, lock: bool = False) -> Task:
    stmt = visible(actor).where(Task.id == task_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    task = await db.scalar(stmt)
    if not task:
        raise missing()
    return task


def query(actor: Actor, f: Filters) -> Select[Task]:
    stmt = visible(actor)
    if f.q:
        stmt = stmt.where(search(f.q, Task.title, Task.description))
    if f.status:
        stmt = stmt.where(Task.status == f.status)
    if f.priority:
        stmt = stmt.where(Task.priority == f.priority)
    if f.assignee_id:
        stmt = stmt.where(Task.assignee_id == f.assignee_id)
    if f.overdue is not None:
        late = (
            Task.deadline.is_not(None)
            & (Task.deadline < utcnow())
            & Task.status.not_in(TASK_CLOSED)
        )
        stmt = stmt.where(late if f.overdue else ~late)
    if f.start:
        stmt = stmt.where(Task.deadline >= utc_bounds(f.start, f.start, actor.org.timezone)[0])
    if f.end:
        stmt = stmt.where(Task.deadline < utc_bounds(f.end, f.end, actor.org.timezone)[1])
    return ordered(stmt, Task, f, "title deadline priority status created_at")


async def summaries(db: AsyncSession, actor: Actor, rows: list[Task]) -> list[Data]:
    if not rows:
        return []
    people = {
        mid: name
        for mid, name in await db.execute(
            select(Membership.id, User.name)
            .join(User)
            .where(
                Membership.org_id == actor.org_id, Membership.id.in_([r.assignee_id for r in rows])
            )
        )
    }
    numbers = {
        oid: number
        for oid, number in await db.execute(
            select(Order.id, Order.number).where(
                Order.org_id == actor.org_id, Order.id.in_([r.order_id for r in rows if r.order_id])
            )
        )
    }
    return [
        dict(
            **fields(row, TASK_FIELDS),
            assignee_name=people.get(row.assignee_id, ""),
            order_number=numbers.get(row.order_id) if row.order_id else None,
            overdue=bool(
                row.deadline and row.deadline < utcnow() and row.status not in TASK_CLOSED
            ),
            transitions=transitions(actor, row),
        )
        for row in rows
    ]


async def list_tasks(db: AsyncSession, actor: Actor, f: Filters) -> Data:
    rows, total = await page(db, query(actor, f), f)
    return f.result(await summaries(db, actor, rows), total)


async def task_detail(db: AsyncSession, actor: Actor, task_id: UUID) -> Data:
    task = await get_task(db, actor, task_id)
    return (await summaries(db, actor, [task]))[0]


async def save_task(
    db: AsyncSession, actor: Actor, data: TaskInput, task_id: UUID | None = None, version: int = 0
) -> Task:
    actor.require("tasks.write")
    await active_member(db, actor.org_id, data.assignee_id)
    if data.order_id:
        order = await get_order(db, actor, data.order_id, lock=True)
        if order.status in CLOSED:
            raise conflict("Заказ уже закрыт")
    if task_id:
        row = await get_task(db, actor, task_id, lock=True)
        check_version(row.version, version)
        if row.status in TASK_CLOSED:
            raise conflict("Задача уже закрыта")
        row.version += 1
    else:
        row = Task(org_id=actor.org_id)
    for k, v in data.model_dump(exclude={"version"}).items():
        setattr(row, k, v)
    db.add(row)
    await db.flush()
    await audit(
        db,
        actor,
        "task.updated" if task_id else "task.created",
        "task",
        row.id,
        {"assignee_id": str(row.assignee_id)},
    )
    await notify(
        db,
        row.org_id,
        row.assignee_id,
        "task.assigned",
        "Задача назначена",
        row.title,
        f"task:{row.id}:{row.version}",
        f"/tasks/{row.id}",
    )
    return row


async def change_task(
    db: AsyncSession, actor: Actor, task_id: UUID, status: str, version: int
) -> Task:
    row = await get_task(db, actor, task_id, lock=True)
    check_version(row.version, version)
    if status not in transitions(actor, row):
        raise conflict("Недоступный переход задачи")
    if status in {"review", "done"} and not all(item["done"] for item in row.checklist):
        raise conflict("Сначала выполните все пункты чек-листа")
    row.status = status
    row.version += 1
    if status == "rework":
        row.rework += 1
    row.completed_at = utcnow() if status == "done" else None
    await audit(db, actor, "task." + status, "task", row.id)
    if status == "review":
        await notify_managers(
            db,
            row.org_id,
            "task.review",
            "Задача на проверке",
            row.title,
            f"review:{row.id}:{row.version}",
            f"/tasks/{row.id}",
        )
    elif status in {"done", "rework", "cancelled"}:
        await notify(
            db,
            row.org_id,
            row.assignee_id,
            "task." + status,
            "Изменён статус задачи",
            row.title,
            f"status:{row.id}:{row.version}",
            f"/tasks/{row.id}",
        )
    await db.flush()
    return row


async def update_checklist(
    db: AsyncSession, actor: Actor, task_id: UUID, checklist: list[Data], version: int
) -> Task:
    row = await get_task(db, actor, task_id, lock=True)
    check_version(row.version, version)
    if row.status in TASK_CLOSED or row.status == "review":
        raise conflict("Чек-лист уже отправлен на проверку")
    parsed = Checklist.model_validate({"checklist": checklist, "version": version})
    if not actor.can("tasks.write") and [x.text for x in parsed.checklist] != [
        x["text"] for x in row.checklist
    ]:
        raise forbidden()
    row.checklist = [x.model_dump() for x in parsed.checklist]
    row.version += 1
    await audit(
        db,
        actor,
        "task.checklist",
        "task",
        row.id,
        {"completed": sum(x.done for x in parsed.checklist)},
    )
    await db.flush()
    return row
