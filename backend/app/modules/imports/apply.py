"""Apply reviewed changes via the same domain services as the API and Telegram bot."""

from decimal import Decimal
from uuid import UUID, uuid5

from pydantic import ValidationError
from sqlalchemy import or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.errors import DomainError
from app.db.models import Customer, Equipment, Order
from app.modules.customers.schemas import CustomerInput
from app.modules.inventory.schemas import EquipmentInput
from app.modules.orders.schemas import OrderInput

from .models import ImportJob, ImportRow
from .normalize import RowProblem
from .planning import Values, reject


def _changed(field: str) -> RowProblem:
    return RowProblem(
        field,
        "После проверки запись изменилась.",
        "Сверьте актуальные данные и загрузите исправленную строку.",
    )


async def _customer(
    db: AsyncSession,
    actor: Actor,
    data: CustomerInput,
    *,
    target_id: UUID | None = None,
    version: str | None = None,
    reuse: bool = False,
) -> Customer:
    from app.modules.customers.service import create_customer, update_customer

    contacts = []
    if data.email:
        contacts.append(Customer.email == data.email)
    if data.phone:
        contacts.append(Customer.phone == data.phone)
    matches = (
        await db.scalars(
            select(Customer)
            .where(
                Customer.org_id == actor.org_id,
                Customer.merged_into.is_(None),
                or_(*contacts),
            )
            .order_by(Customer.id)
            .with_for_update()
            .limit(2)
        )
    ).all()
    if not matches and not target_id:
        return await create_customer(db, actor, data)
    if len(matches) == 1:
        current = matches[0]
        if target_id and current.id == target_id and current.updated_at.isoformat() == version:
            return await update_customer(db, actor, target_id, data)
        if reuse and (
            current.name == data.name
            and current.status != "archived"
            and current.email == data.email
            and current.phone == data.phone
        ):
            return current
    raise _changed("customer")


async def _equipment(db: AsyncSession, actor: Actor, row: ImportRow, payload: Values) -> UUID:
    from app.modules.inventory.service import create_equipment, update_equipment

    data = EquipmentInput.model_validate(payload)
    current = await db.scalar(
        select(Equipment)
        .where(
            Equipment.org_id == actor.org_id,
            Equipment.sku == data.sku,
        )
        .with_for_update()
    )
    if not row.target_id and not current:
        return (await create_equipment(db, actor, data)).id
    if (
        current
        and current.id == row.target_id
        and current.updated_at.isoformat() == row.normalized["version_at"]
    ):
        return (await update_equipment(db, actor, current.id, data)).id
    raise _changed("sku")


async def _order(db: AsyncSession, actor: Actor, row: ImportRow, payload: Values) -> UUID:
    from app.modules.orders.service import create_order, transition, update_order

    data = OrderInput.model_validate(payload["order"])
    if payload["new_customer"]:
        customer = await _customer(
            db, actor, CustomerInput.model_validate(payload["new_customer"]), reuse=True
        )
        data = data.model_copy(update={"customer_id": customer.id})
    if row.target_id:
        order = await update_order(db, actor, row.target_id, data, payload["version"])
    else:
        if data.external_id and await db.scalar(
            select(Order.id).where(
                Order.org_id == actor.org_id,
                Order.source == "import",
                Order.external_id == data.external_id,
            )
        ):
            raise _changed("external_id")
        key = str(uuid5(row.job_id, f"row:{row.row_number}"))
        order = await create_order(db, actor, data, key)
    if order.total != Decimal(payload["amount"]):
        raise _changed("amount")
    if payload["status"] == "clarification" and order.status != "clarification":
        order = await transition(db, actor, order.id, "clarification", order.version)
    return order.id


async def _apply(db: AsyncSession, actor: Actor, row: ImportRow, entity: str) -> UUID:
    payload = row.normalized["payload"]
    if entity == "customers":
        customer = await _customer(
            db,
            actor,
            CustomerInput.model_validate(payload),
            target_id=row.target_id,
            version=row.normalized["version_at"],
        )
        return customer.id
    if entity == "equipment":
        return await _equipment(db, actor, row, payload)
    return await _order(db, actor, row, payload)


async def apply_batch(
    db: AsyncSession, actor: Actor, job: ImportJob, rows: list[ImportRow]
) -> None:
    # Serialize overlapping customer imports, including new customers created by order imports.
    scope = "inventory" if job.entity == "equipment" else "contacts"
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k,0))"),
        {"k": f"databridge:{actor.org_id}:{scope}"},
    )
    for row in rows:
        try:
            async with db.begin_nested():
                target = await _apply(db, actor, row, job.entity)
                await db.flush()
        except (RowProblem, DomainError, IntegrityError, ValidationError) as exc:
            if isinstance(exc, DomainError) and exc.status == 403:
                raise
            if isinstance(exc, RowProblem):
                problem = exc
            elif isinstance(exc, DomainError):
                problem = RowProblem("row", exc.message)
            else:
                problem = _changed("row")
            reject(db, job, row, problem)
            job.valid -= 1
            job.skipped += 1
        else:
            if row.target_id:
                job.updated += 1
                row.status = "updated"
            else:
                job.created += 1
                row.status = "created"
            row.target_id = target
        job.processed += 1
