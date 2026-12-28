from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.errors import conflict, forbidden, missing
from app.core.events import audit
from app.core.schemas import Data, Filters, Input, fields
from app.db.base import utcnow
from app.db.models import LoginSession, Membership, Task, User
from app.db.query import scoped_get, search
from app.modules.tasks.service import TASK_CLOSED

type Clock = Annotated[str, Field(pattern="^([01][0-9]|2[0-3]):[0-5][0-9]$")]


class Schedule(Input):
    days: list[Annotated[int, Field(ge=0, le=6)]] = Field(max_length=7)
    start: Clock
    end: Clock

    @model_validator(mode="after")
    def valid(self) -> "Schedule":
        if self.end <= self.start or len(set(self.days)) != len(self.days):
            raise ValueError("Проверьте границы смены и дни недели")
        return self


class EmployeeEdit(Input):
    role: (
        Literal["owner", "administrator", "manager", "employee", "warehouse", "courier"] | None
    ) = None
    available: bool | None = None
    active: bool | None = None
    specializations: list[Annotated[str, Field(min_length=1, max_length=120)]] | None = Field(
        default=None, max_length=50
    )
    schedule: Schedule | None = None


async def edit(db: AsyncSession, actor: Actor, member_id: UUID, data: EmployeeEdit) -> None:
    actor.require("team")
    member = await scoped_get(db, Membership, actor.org_id, member_id, lock=True)
    if member.role == "customer":
        raise missing()
    if (
        actor.role != "owner"
        and (member.role in {"administrator", "owner"} or data.role in {"administrator", "owner"})
        and actor.member_id != member_id
    ):
        raise forbidden()
    changed_role = data.role is not None and data.role != member.role
    if changed_role and (
        member.role == "owner" or data.role == "owner" or actor.member_id == member_id
    ):
        raise forbidden()
    if data.active is False and (member.role == "owner" or member_id == actor.member_id):
        raise conflict("Нельзя заблокировать владельца или собственную учётную запись")
    changes = data.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(member, k, v)
    if changed_role or not member.active:
        await db.execute(
            update(LoginSession)
            .where(LoginSession.org_id == actor.org_id, LoginSession.member_id == member_id)
            .values(revoked=True)
        )
    await audit(db, actor, "employee.updated", "membership", member.id, changes)
    await db.flush()


async def team(
    db: AsyncSession,
    actor: Actor,
    f: Filters,
    *,
    member_id: UUID | None = None,
    period: tuple[datetime, datetime] | None = None,
    limit: bool = True,
) -> Data:
    if member_id != actor.member_id or actor.role == "customer":
        actor.require("team.read")
    stmt = (
        select(Membership, User)
        .join(User)
        .where(Membership.org_id == actor.org_id, Membership.role != "customer")
    )
    if member_id:
        stmt = stmt.where(Membership.id == member_id)
    if f.q:
        stmt = stmt.where(search(f.q, User.name, User.email))
    if f.status in {"active", "blocked"}:
        stmt = stmt.where(Membership.active == (f.status == "active"))
    elif f.status:
        stmt = stmt.where(Membership.role == f.status)
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    stmt = stmt.order_by(User.name, Membership.id)
    if limit:
        stmt = stmt.offset(f.offset).limit(f.size)
    rows = list(await db.execute(stmt))
    done = Task.status == "done"
    open_task = Task.status.not_in(TASK_CLOSED)
    q = (
        select(
            Task.assignee_id,
            func.count(),
            func.count().filter(done),
            func.count().filter(open_task, Task.deadline < utcnow()),
            func.count().filter(open_task),
            func.sum(Task.rework),
            func.avg(func.extract("epoch", Task.completed_at - Task.created_at)).filter(done),
            func.count().filter(done, Task.completed_at <= Task.deadline),
            func.count().filter(done, Task.deadline.is_not(None)),
        )
        .where(Task.org_id == actor.org_id, Task.assignee_id.in_([m.id for m, _ in rows]))
        .group_by(Task.assignee_id)
    )
    if period:
        q = q.where(Task.created_at >= period[0], Task.created_at < period[1])
    stats = {
        mid: dict(
            total=n,
            completed=completed,
            overdue=overdue,
            active=active,
            rework=rework,
            avg_hours=round(float(seconds or 0) / 3600, 1),
            on_time_pct=round(100 * in_time / due, 1) if due else 0,
        )
        for mid, n, completed, overdue, active, rework, seconds, in_time, due in await db.execute(q)
    }
    empty = dict(total=0, completed=0, overdue=0, active=0, rework=0, avg_hours=0, on_time_pct=0)
    return f.result(
        [
            dict(
                **fields(m, "id created_at user_id role active available specializations schedule"),
                name=user.name,
                email=user.email,
                stats=stats.get(m.id, empty),
            )
            for m, user in rows
        ],
        total,
    )


async def employee_detail(db: AsyncSession, actor: Actor, member_id: UUID) -> Data:
    result = await team(db, actor, Filters(), member_id=member_id)
    if not result["items"]:
        raise missing()
    return dict(result["items"][0])
