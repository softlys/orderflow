from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from app.core.schemas import Amount, Input, Priority, Source, Version


class LineInput(Input):
    equipment_id: UUID
    quantity: int = Field(gt=0, le=1_000_000)


class OrderInput(Input):
    customer_id: UUID
    items: list[LineInput] = Field(min_length=1, max_length=100)
    start_date: date
    end_date: date
    manager_id: UUID | None = None
    source: Source = "web"
    address: str = Field(default="", max_length=500)
    delivery_fee: Amount = Decimal(0)
    discount: Amount = Decimal(0)
    priority: Priority = "normal"
    deadline: AwareDatetime | None = None
    notes: str = ""
    external_id: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def validate_order(self) -> "OrderInput":
        if self.end_date <= self.start_date:
            raise ValueError("Дата возврата должна быть позже даты выдачи")
        if len({item.equipment_id for item in self.items}) != len(self.items):
            raise ValueError("Укажите суммарное количество для каждой позиции")
        if self.external_id == "":
            self.external_id = None
        return self


class Edit(OrderInput, Version):
    pass


class Assign(Version):
    assignee_id: UUID | None = None


class Extend(Version):
    end_date: date


class ReturnLine(LineInput):
    damaged: int = Field(default=0, ge=0)


class Return(Version):
    items: list[ReturnLine] = Field(min_length=1, max_length=100)
    note: str = Field(default="", max_length=1000)


class PaymentInput(Input):
    kind: Literal["payment", "refund", "deposit", "deposit_return"]
    amount: Amount = Field(gt=0)
    note: str = Field(default="", max_length=1000)


class Void(Input):
    reason: str = Field(min_length=1, max_length=1000)


class BatchItem(Version):
    id: UUID


class BulkOrders(Input):
    orders: list[BatchItem] = Field(min_length=1, max_length=100)
    status: str
    reason: str | None = None
