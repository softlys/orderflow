"""Russian is the default even if Telegram sends another system language."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

type Language = Literal["ru", "en"]

_LABELS = {
    # Orders
    "new": ("Новый", "New"),
    "clarification": ("Требует уточнения", "Needs clarification"),
    "confirmed": ("Подтверждён", "Confirmed"),
    "assigned": ("Назначен исполнитель", "Assigned"),
    "preparing": ("В подготовке", "Preparing"),
    "ready": ("Готов к выдаче", "Ready"),
    "delivering": ("В доставке", "In transit"),
    "issued": ("Выдан", "Issued"),
    "awaiting_return": ("Ожидает возврата", "Awaiting return"),
    "returned": ("Возвращён", "Returned"),
    "completed": ("Завершён", "Completed"),
    "cancelled": ("Отменён", "Cancelled"),
    # Payments
    "paid": ("Оплачен", "Paid"),
    "unpaid": ("Не оплачен", "Unpaid"),
    "partial": ("Частичная оплата", "Partly paid"),
    "refunded": ("Возврат средств", "Refunded"),
    # Tasks
    "accepted": ("Принята", "Accepted"),
    "in_progress": ("В работе", "In progress"),
    "review": ("На проверке", "In review"),
    "done": ("Выполнена", "Done"),
    "rework": ("На доработке", "Needs changes"),
    "low": ("Низкий", "Low"),
    "normal": ("Обычный", "Normal"),
    "high": ("Высокий", "High"),
    "urgent": ("Срочный", "Urgent"),
    # Roles
    "owner": ("Владелец", "Owner"),
    "administrator": ("Администратор", "Administrator"),
    "manager": ("Менеджер", "Manager"),
    "employee": ("Сотрудник", "Employee"),
    "courier": ("Курьер", "Courier"),
    "warehouse": ("Склад", "Warehouse"),
    "customer": ("Клиент", "Customer"),
}

_TASK_ACTIONS = {
    "accepted": ("Принять задачу", "Accept task"),
    "in_progress": ("Начать выполнение", "Start work"),
    "review": ("Завершить и отправить на проверку", "Submit for review"),
    "done": ("Подтвердить выполнение", "Approve"),
    "rework": ("Вернуть на доработку", "Request changes"),
    "cancelled": ("Отменить задачу", "Cancel task"),
}


class Copy:
    def __init__(self, language: Language):
        self.language = language

    def __call__(self, ru: str, en: str) -> str:
        return en if self.language == "en" else ru

    def label(self, status: str) -> str:
        return self(*_LABELS[status]) if status in _LABELS else status

    def task_action(self, status: str) -> str:
        return self(*_TASK_ACTIONS[status]) if status in _TASK_ACTIONS else self.label(status)

    def money(self, amount: Decimal | str, currency: str) -> str:
        value = f"{Decimal(amount):,.2f}"
        if self.language == "ru":
            value = value.replace(",", " ").replace(".", ",")
        return f"{value} {currency}"

    def date(self, value: date | str) -> str:
        dt = date.fromisoformat(value) if isinstance(value, str) else value
        return dt.strftime(self("%d.%m.%Y", "%Y-%m-%d"))

    def deadline(self, value: datetime | str | None, tz: str) -> str:
        if not value:
            return self("не задан", "not set")
        dt = datetime.fromisoformat(value) if isinstance(value, str) else value
        return dt.astimezone(ZoneInfo(tz)).strftime(self("%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M"))


def short(label: str, limit: int = 38) -> str:
    compact = " ".join(label.split())
    return compact[: limit - 1] + "…" if len(compact) > limit else compact
