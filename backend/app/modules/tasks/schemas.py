from uuid import UUID

from pydantic import AwareDatetime, Field

from app.core.schemas import Input, Priority, Version


class Check(Input):
    text: str = Field(min_length=1, max_length=200)
    done: bool = False


class Checklist(Version):
    checklist: list[Check] = Field(max_length=100)


class TaskInput(Input):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    order_id: UUID | None = None
    assignee_id: UUID
    priority: Priority = "normal"
    deadline: AwareDatetime | None = None
    checklist: list[Check] = Field(default_factory=list, max_length=100)


class EditTask(TaskInput, Version):
    pass
