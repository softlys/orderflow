"""Normalize only selected cells. The source values stay available for the issue workbook."""

import hashlib
import json
import re
import unicodedata
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from app.core.errors import DomainError
from app.modules.customers.schemas import normalize_email, normalize_phone

from .fields import FIELDS, REQUIRED, canonical

_STATUS = {
    "customers": {
        "active": "active",
        "активен": "active",
        "активный": "active",
        "действующий": "active",
        "vip": "vip",
        "вип": "vip",
        "архив": "archived",
        "архивный": "archived",
        "archived": "archived",
    },
    "orders": {
        "new": "new",
        "новый": "new",
        "новая": "new",
        "уточнение": "clarification",
        "требуетуточнения": "clarification",
        "clarification": "clarification",
    },
}
_MONEY_FIELDS = {"daily_rate", "weekly_rate", "deposit", "amount"}
_HINTS = {
    "quantity": "Введите целое количество от 1 до 1 000 000. На складе допустим ноль.",
    "phone": "Введите номер с кодом страны, например +7 000 000-00-01.",
    "email": "Проверьте адрес, например demo@example.com.",
    "status": "Используйте активный, VIP или архив для клиента, новый или уточнение для заказа.",
    "start_date": "Введите дату выдачи как ДД.ММ.ГГГГ или ГГГГ-ММ-ДД.",
    "end_date": "Укажите дату возврата позже выдачи. День возврата не оплачивается.",
    "sku": "Сверьте артикул с каталогом оборудования.",
    "external_id": "Укажите уникальный номер из внешней системы.",
    "customer": "Укажите хотя бы один контакт клиента, телефон или email.",
}


class RowProblem(Exception):
    def __init__(
        self,
        field: str,
        message: str,
        suggestion: str | None = None,
        *,
        duplicate: bool = False,
    ):
        super().__init__(message)
        self.field = field
        self.message = message
        self.suggestion = suggestion or _HINTS.get(field, "Исправьте значение в исходной таблице.")
        self.duplicate = duplicate


def check_mapping(entity: str, mapping: dict[str, str], headers: list[str] | None = None) -> None:
    values = set(mapping.values())
    if headers is not None and not set(mapping).issubset(headers):
        raise DomainError("invalid_mapping", "В таблице нет указанного заголовка.", 422)
    if len(mapping) != len(values) or not values.issubset(FIELDS[entity]):
        raise DomainError("invalid_mapping", "Сопоставьте каждое поле не более одного раза.", 422)
    missing = set(REQUIRED[entity]) - values
    if missing:
        raise DomainError(
            "missing_columns", "Сопоставьте обязательные поля: " + ", ".join(sorted(missing)), 422
        )
    if entity != "equipment" and not values.intersection(("phone", "email")):
        raise DomainError(
            "missing_contact", "Сопоставьте телефон или email для поиска клиента.", 422
        )


def _money(raw: str) -> str:
    value = re.sub(r"\s*(?:₽|руб\.?|RUB|USD|EUR|€|\$)$", "", raw, flags=re.IGNORECASE)
    if not re.fullmatch(r"(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:[,.]\d{1,2})?", value):
        raise ValueError
    amount = Decimal("".join(value.split()).replace(",", "."))
    if amount >= 10**12:
        raise ValueError
    return format(amount, ".2f")


def _date(value: str) -> str:
    if re.fullmatch(r"\d{5}", value):
        # Excel's 1900 system with its historical leap-year offset, for modern serials.
        return (date(1899, 12, 30) + timedelta(days=int(value))).isoformat()
    value = re.sub(r"(?:T| )\d\d:\d\d(?::\d\d)?$", "", value)
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError


def _value(entity: str, field: str, raw: str) -> str | int | list[str]:
    value = raw.strip()
    normalized = unicodedata.normalize("NFKC", value).lstrip("\ufeff \t\n\r")
    if normalized.startswith(("=", "@", "-", "+")) and not (
        field == "phone" and normalized.startswith("+")
    ):
        raise RowProblem(
            field, "Недопустимый префикс ячейки.", "Укажите обычное текстовое значение."
        )
    try:
        if field == "phone":
            return normalize_phone(value)
        if field == "email":
            return normalize_email(value)
        if field in {"start_date", "end_date"}:
            return _date(value)
        if field in _MONEY_FIELDS:
            return _money(value)
        if field == "quantity":
            if not re.fullmatch(r"\d{1,7}(?:[.,]0{1,2})?", value):
                raise ValueError
            quantity = int(re.split("[.,]", value)[0])
            if not (0 if entity == "equipment" else 1) <= quantity <= 1_000_000:
                raise ValueError
            return quantity
        if field == "tags":
            return list(dict.fromkeys(t.strip() for t in re.split("[,;|]", value) if t.strip()))
        if field == "sku":
            return value.upper()
        if field == "status":
            return _STATUS[entity][canonical(value)]
    except (ValueError, KeyError) as exc:
        if field in _MONEY_FIELDS:
            raise RowProblem(
                field, "Некорректная сумма.", "Введите число, например 1 200,50."
            ) from exc
        raise RowProblem(field, "Недопустимое значение поля.") from exc
    return value


def mapped_values(headers: list[str], mapping: dict[str, str], raw: list[str]) -> dict[str, str]:
    return {
        mapping[h]: raw[i] if i < len(raw) else "" for i, h in enumerate(headers) if h in mapping
    }


def normalize(entity: str, raw: dict[str, str]) -> dict[str, Any]:
    for field in REQUIRED[entity]:
        if not raw.get(field, "").strip():
            raise RowProblem(field, "Обязательное поле не заполнено.")
    result = {field: _value(entity, field, value) for field, value in raw.items() if value.strip()}
    if entity != "equipment" and not (result.get("phone") or result.get("email")):
        raise RowProblem("customer", "Не указан контакт клиента.")
    if entity == "orders" and str(result["end_date"]) <= str(result["start_date"]):
        raise RowProblem("end_date", "Дата возврата должна быть позже даты выдачи.")
    return result


def identities(entity: str, data: dict[str, Any]) -> list[str]:
    """Distinct external order IDs let a customer request equivalent orders intentionally."""
    if entity == "customers":
        keys = [field + ":" + data[field] for field in ("phone", "email") if field in data]
    elif entity == "equipment":
        keys = ["sku:" + data["sku"]]
    else:
        keys = [data.get("external_id") or json.dumps(data, sort_keys=True)]
    return [hashlib.sha256(key.encode()).hexdigest() for key in keys]
