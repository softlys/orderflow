"""Build a reviewed, normalized change set with a single lookup per entity and batch."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.errors import DomainError
from app.db.models import Customer, Equipment, Order
from app.modules.customers.schemas import CustomerInput
from app.modules.inventory.schemas import EquipmentInput
from app.modules.orders.pricing import order_total, rental_price
from app.modules.orders.schemas import LineInput, OrderInput

from .models import ImportIssue, ImportJob, ImportRow
from .normalize import RowProblem, identities, mapped_values, normalize

type Values = dict[str, Any]


class Lookup:
    def __init__(self) -> None:
        self.contacts: dict[str, list[Customer]] = defaultdict(list)
        self.equipment: dict[str, Equipment] = {}
        self.orders: dict[str, Order] = {}

    async def load(self, db: AsyncSession, job: ImportJob, records: list[Values]) -> None:
        if job.entity in {"customers", "orders"}:
            phones = {r["phone"] for r in records if r.get("phone")}
            emails = {r["email"] for r in records if r.get("email")}
            contacts = await db.scalars(
                select(Customer).where(
                    Customer.org_id == job.org_id,
                    Customer.merged_into.is_(None),
                    or_(Customer.phone.in_(phones), Customer.email.in_(emails)),
                )
            )
            for contact in contacts:
                for key in (contact.phone, contact.email):
                    if key:
                        self.contacts[key].append(contact)
        if job.entity in {"equipment", "orders"}:
            skus = {r["sku"] for r in records}
            products = await db.scalars(
                select(Equipment).where(
                    Equipment.org_id == job.org_id,
                    Equipment.sku.in_(skus),
                )
            )
            self.equipment = {item.sku: item for item in products}
        if job.entity == "orders":
            refs = {r["external_id"] for r in records if r.get("external_id")}
            found = await db.scalars(
                select(Order).where(
                    Order.org_id == job.org_id,
                    Order.source == "import",
                    Order.external_id.in_(refs),
                )
            )
            self.orders = {order.external_id: order for order in found if order.external_id}

    def customer(self, data: Values) -> Customer | None:
        matches = {
            contact
            for key in ("phone", "email")
            if key in data
            for contact in self.contacts[data[key]]
        }
        if len(matches) > 1:
            raise RowProblem(
                "customer",
                "Найдено несколько совпадений.",
                "Разберите дубликаты вручную в разделе «Клиенты».",
            )
        if not matches:
            return None
        match = matches.pop()
        for field in ("phone", "email"):
            current = getattr(match, field)
            if current and data.get(field) and data[field] != current:
                raise RowProblem(
                    field,
                    "Контакты расходятся с карточкой клиента.",
                    "Сверьте телефон и email вручную.",
                )
        return match


def _check_mode(mode: str, found: bool, field: str) -> None:
    if found and mode in {"create", "skip", "validate"}:
        raise RowProblem(
            field,
            "Запись уже существует.",
            "Для изменения существующей записи выберите обновление.",
            duplicate=mode != "create",
        )
    if not found and mode == "update":
        raise RowProblem(
            field,
            "Запись для обновления не найдена.",
            "Проверьте ключ или выберите создание и обновление.",
        )


def _customer_payload(data: Values, existing: Customer | None) -> Values:
    base: Values = (
        {key: getattr(existing, key) for key in CustomerInput.model_fields}
        if existing
        else {"source": "import"}
    )
    for field in ("name", "email", "phone", "company", "status", "tags"):
        if field in data:
            base[field] = data[field]
    if "address" in data:
        base["addresses"] = list(dict.fromkeys([*base.get("addresses", []), data["address"]]))
    if "comment" in data:
        base["notes"] = data["comment"]
    return CustomerInput.model_validate(base).model_dump(mode="json")


def _equipment_payload(data: Values, existing: Equipment | None) -> Values:
    base = (
        {key: getattr(existing, key) for key in EquipmentInput.model_fields if key != "category"}
        if existing
        else {}
    )
    if existing and data["quantity"] < existing.damaged:
        raise RowProblem("quantity", "Количество меньше числа повреждённых единиц.")
    return EquipmentInput.model_validate(base | data).model_dump(mode="json")


def _order_payload(
    data: Values,
    customer: Customer | None,
    product: Equipment | None,
    existing: Order | None,
    actor: Actor,
) -> Values:
    if (
        not product
        or product.status != "available"
        or product.quantity - product.damaged < data["quantity"]
    ):
        raise RowProblem("sku", "Позиция не найдена или складской остаток недостаточен.")
    if customer and customer.status == "archived":
        raise RowProblem(
            "customer", "Карточка клиента в архиве.", "Восстановите клиента перед созданием заказа."
        )
    if not customer and not data.get("name"):
        raise RowProblem("name", "Клиент не найден.", "Укажите имя для создания нового клиента.")
    if existing and (
        existing.status not in {"new", "clarification"}
        or not customer
        or existing.customer_id != customer.id
    ):
        raise RowProblem(
            "external_id",
            "Заказ уже в работе или принадлежит другому клиенту.",
            "Откройте заказ и проверьте его вручную.",
        )
    if existing and existing.status == "clarification" and data.get("status") == "new":
        raise RowProblem("status", "Возврат к начальному статусу через импорт недоступен.")
    start, end = date.fromisoformat(data["start_date"]), date.fromisoformat(data["end_date"])
    days = (end - start).days
    if days > actor.org.max_rental_days:
        raise RowProblem("end_date", "Превышен допустимый срок аренды.")
    address = data.get("address", existing.address if existing else "")
    delivery = (
        existing.delivery_fee if existing else actor.org.delivery_fee if address else Decimal(0)
    )
    discount = existing.discount if existing else Decimal(0)
    unit_price = rental_price(product.daily_rate, product.weekly_rate, days)
    amount = order_total(unit_price * data["quantity"], discount, delivery)
    if "amount" in data and Decimal(data["amount"]) != amount:
        raise RowProblem(
            "amount",
            "Сумма расходится с тарифами и доставкой.",
            f"Ожидается {amount} {actor.org.currency}. Уточните тариф или удалите сумму.",
        )
    new_customer = (
        None
        if customer
        else _customer_payload(
            {k: data[k] for k in ("name", "email", "phone") if k in data},
            None,
        )
    )
    order = OrderInput.model_validate(
        dict(
            customer_id=customer.id if customer else UUID(int=0),
            source="import",
            manager_id=existing.manager_id if existing else actor.member_id,
            items=[LineInput(equipment_id=product.id, quantity=data["quantity"])],
            start_date=start,
            end_date=end,
            external_id=data.get("external_id"),
            address=address,
            delivery_fee=delivery,
            discount=discount,
            notes=data.get("comment", existing.notes if existing else ""),
            priority=existing.priority if existing else "normal",
            deadline=existing.deadline if existing else None,
        )
    )
    return {
        "order": order.model_dump(mode="json"),
        "new_customer": new_customer,
        "status": data.get("status"),
        "version": existing.version if existing else None,
        "amount": str(amount),
        "sku": product.sku,
    }


def _plan(job: ImportJob, row: ImportRow, data: Values, lookup: Lookup, actor: Actor) -> None:
    target: Customer | Equipment | Order | None
    if job.entity == "customers":
        existing_customer = lookup.customer(data)
        _check_mode(
            job.mode, existing_customer is not None, "phone" if data.get("phone") else "email"
        )
        payload = _customer_payload(data, existing_customer)
        target = existing_customer
    elif job.entity == "equipment":
        existing_product = lookup.equipment.get(data["sku"])
        _check_mode(job.mode, existing_product is not None, "sku")
        payload = _equipment_payload(data, existing_product)
        target = existing_product
    else:
        existing_order = lookup.orders.get(data.get("external_id", ""))
        _check_mode(job.mode, existing_order is not None, "external_id")
        payload = _order_payload(
            data, lookup.customer(data), lookup.equipment.get(data["sku"]), existing_order, actor
        )
        target = existing_order
    row.target_id = target.id if target else None
    row.normalized = {
        "payload": payload,
        "version_at": target.updated_at.isoformat() if target else None,
    }


def reject(db: AsyncSession, job: ImportJob, row: ImportRow, problem: RowProblem) -> None:
    raw = mapped_values(job.headers, job.mapping, row.raw)
    value = raw.get(problem.field, "")
    if problem.field == "customer":
        value = raw.get("phone") or raw.get("email") or ""
    db.add(
        ImportIssue(
            org_id=job.org_id,
            job_id=job.id,
            row=row.row_number,
            field=problem.field,
            value=value,
            message=problem.message[:500],
            suggestion=problem.suggestion[:500],
        )
    )
    if problem.duplicate:
        row.status = "duplicate"
        job.duplicates += 1
    else:
        row.status = "invalid"
        job.invalid += 1


async def validate_batch(
    db: AsyncSession, actor: Actor, job: ImportJob, rows: list[ImportRow]
) -> None:
    candidates: list[tuple[ImportRow, Values, list[str]]] = []
    for row in rows:
        try:
            if len(row.raw) > len(job.headers):
                raise RowProblem(
                    "row",
                    "Значений больше, чем заголовков.",
                    "Проверьте разделители и строки заголовков.",
                )
            data = normalize(job.entity, mapped_values(job.headers, job.mapping, row.raw))
            candidates.append((row, data, identities(job.entity, data)))
        except RowProblem as exc:
            reject(db, job, row, exc)
    if not candidates:
        return
    lookup = Lookup()
    await lookup.load(db, job, [data for _, data, _ in candidates])
    previous = await db.scalars(
        select(ImportRow.identity_keys).where(
            ImportRow.org_id == job.org_id,
            ImportRow.job_id == job.id,
            ImportRow.identity_keys.overlap([key for _, _, keys in candidates for key in keys]),
        )
    )
    seen = {key for previous_row in previous for key in previous_row}
    for row, data, keys in candidates:
        try:
            if seen.intersection(keys):
                field = (
                    "sku"
                    if job.entity == "equipment"
                    else "external_id"
                    if job.entity == "orders" and "external_id" in data
                    else "customer"
                )
                raise RowProblem(
                    field,
                    "Повтор строки в этом файле.",
                    "Удалите повтор или задайте отдельный номер заказа.",
                    duplicate=True,
                )
            _plan(job, row, data, lookup, actor)
            row.identity_keys = keys
            seen.update(keys)
            row.status = "valid"
            job.valid += 1
        except RowProblem as exc:
            reject(db, job, row, exc)
        except ValidationError as exc:
            error = exc.errors(include_input=False)[0]
            key = str(error["loc"][0]) if error["loc"] else "row"
            reject(db, job, row, RowProblem(key, "Значение не прошло проверку данных."))
        except DomainError as exc:
            reject(db, job, row, RowProblem("amount", exc.message))
