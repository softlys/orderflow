from decimal import Decimal
from uuid import UUID

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import MANAGERS, Actor, active_member
from app.core.errors import conflict, missing
from app.core.events import audit
from app.core.schemas import Data, Filters, fields
from app.db.base import utcnow
from app.db.models import Attachment, Comment, Customer, Membership, Order, User
from app.db.query import ordered, page, scoped_get, search
from app.modules.crm.models import CRMContact
from app.modules.customers.schemas import CustomerInput, normalize_email, normalize_phone
from app.modules.leads.models import Lead

__all__ = [
    "normalize_email",
    "normalize_phone",
    "create_customer",
    "update_customer",
    "customer_detail",
    "list_customers",
    "duplicates",
    "merge",
    "query",
    "summaries",
]

CUSTOMER_FIELDS = "id name last_name company phone email telegram_id telegram_username addresses source manager_id tags status notes created_at updated_at last_activity"


async def create_customer(db: AsyncSession, actor: Actor, data: CustomerInput) -> Customer:
    actor.require("customers.write")
    if data.manager_id:
        await active_member(db, actor.org_id, data.manager_id, MANAGERS)
    customer = Customer(org_id=actor.org_id, **data.model_dump())
    db.add(customer)
    await db.flush()
    await audit(db, actor, "customer.created", "customer", customer.id, {"source": customer.source})
    return customer


async def update_customer(
    db: AsyncSession, actor: Actor, customer_id: UUID, data: CustomerInput
) -> Customer:
    actor.require("customers.write")
    row = await scoped_get(db, Customer, actor.org_id, customer_id, lock=True)
    if row.merged_into:
        raise conflict("Карточка уже объединена")
    if data.manager_id:
        await active_member(db, actor.org_id, data.manager_id, MANAGERS)
    changed = []
    for field, value in data.model_dump().items():
        if getattr(row, field) != value:
            changed.append(field)
            setattr(row, field, value)
    row.last_activity = utcnow()
    await audit(db, actor, "customer.updated", "customer", row.id, {"fields": changed})
    await db.flush()
    return row


def query(actor: Actor, f: Filters) -> Select[Customer]:
    actor.require("customers.read")
    stmt = select(Customer).where(Customer.org_id == actor.org_id, Customer.merged_into.is_(None))
    if f.q:
        stmt = stmt.where(
            search(
                f.q,
                Customer.name,
                Customer.last_name,
                Customer.company,
                Customer.email,
                Customer.phone,
                Customer.telegram_username,
                func.concat(Customer.name, " ", Customer.last_name),
            )
        )
    if f.status:
        stmt = stmt.where(Customer.status == f.status)
    if f.tag:
        stmt = stmt.where(Customer.tags.contains([f.tag]))
    if f.manager_id:
        stmt = stmt.where(Customer.manager_id == f.manager_id)
    if f.source:
        stmt = stmt.where(Customer.source == f.source)
    return ordered(stmt, Customer, f, "created_at last_activity name company email phone status")


async def summaries(db: AsyncSession, org_id: UUID, rows: list[Customer]) -> list[Data]:
    if not rows:
        return []
    totals = {
        cid: (count, total)
        for cid, count, total in (
            await db.execute(
                select(Order.customer_id, func.count(), func.sum(Order.total))
                .where(
                    Order.org_id == org_id,
                    Order.customer_id.in_([r.id for r in rows]),
                    Order.status != "cancelled",
                )
                .group_by(Order.customer_id)
            )
        )
    }
    names = {
        member_id: name
        for member_id, name in await db.execute(
            select(Membership.id, User.name)
            .join(User)
            .where(
                Membership.org_id == org_id,
                Membership.id.in_([r.manager_id for r in rows if r.manager_id]),
            )
        )
    }
    result: list[Data] = []
    for row in rows:
        count, total = totals.get(row.id, (0, Decimal("0.00")))
        result.append(
            dict(
                **fields(row, CUSTOMER_FIELDS),
                orders_count=count,
                total=total,
                average=(total / count).quantize(Decimal("0.01")) if count else Decimal("0.00"),
                manager_name=names.get(row.manager_id) if row.manager_id else None,
            )
        )
    return result


async def list_customers(db: AsyncSession, actor: Actor, f: Filters) -> Data:
    rows, total = await page(db, query(actor, f), f)
    return f.result(await summaries(db, actor.org_id, rows), total)


async def customer_detail(db: AsyncSession, actor: Actor, customer_id: UUID) -> Data:
    actor.require("customers.read")
    row = await scoped_get(db, Customer, actor.org_id, customer_id)
    return (await summaries(db, actor.org_id, [row]))[0]


async def duplicates(db: AsyncSession, actor: Actor, customer_id: UUID) -> list[Data]:
    actor.require("customers.read")
    customer = await scoped_get(db, Customer, actor.org_id, customer_id)
    matches = [(Customer.name == customer.name) & (Customer.last_name == customer.last_name)]
    for key in ("email", "phone", "telegram_username"):
        if value := getattr(customer, key):
            matches.append(getattr(Customer, key) == value)
    rows = await db.scalars(
        select(Customer)
        .where(
            Customer.org_id == actor.org_id,
            Customer.id != customer.id,
            Customer.merged_into.is_(None),
            or_(*matches),
        )
        .limit(50)
    )
    return await summaries(db, actor.org_id, list(rows))


async def merge(db: AsyncSession, actor: Actor, primary: UUID, duplicate: UUID) -> Customer:
    actor.require("customers.write")
    if primary == duplicate:
        raise conflict("Выберите две разные карточки")
    org = actor.org_id
    pair = {
        c.id: c
        for c in await db.scalars(
            select(Customer)
            .where(
                Customer.org_id == org,
                Customer.id.in_([primary, duplicate]),
                Customer.merged_into.is_(None),
            )
            .order_by(Customer.id)
            .with_for_update()
        )
    }
    if len(pair) != 2:
        raise missing()
    keep, old = pair[primary], pair[duplicate]
    members = list(
        await db.scalars(
            select(Membership)
            .where(Membership.org_id == org, Membership.customer_id.in_([primary, duplicate]))
            .with_for_update()
        )
    )
    if len(members) > 1 or (
        keep.telegram_id and old.telegram_id and keep.telegram_id != old.telegram_id
    ):
        raise conflict("У клиентов разные учётные записи. Сначала проверьте доступ")
    contacts = list(
        await db.scalars(
            select(CRMContact)
            .where(CRMContact.org_id == org, CRMContact.customer_id.in_([primary, duplicate]))
            .with_for_update()
        )
    )
    if len({c.provider for c in contacts}) < len(contacts) or (
        old.crm_id and keep.crm_id and old.crm_id != keep.crm_id
    ):
        raise conflict("Сначала объедините разные контакты во внешней CRM")
    if members:
        members[0].customer_id = primary
    for contact in contacts:
        contact.customer_id = primary
    telegram_id = old.telegram_id
    old.telegram_id = None
    old.merged_into = primary
    old.status = "archived"
    await db.flush()
    for key in (
        "email",
        "phone",
        "company",
        "last_name",
        "manager_id",
        "telegram_username",
        "crm_id",
    ):
        if not getattr(keep, key):
            setattr(keep, key, getattr(old, key))
    keep.telegram_id = keep.telegram_id or telegram_id
    keep.tags = list(dict.fromkeys(keep.tags + old.tags))
    keep.addresses = list(dict.fromkeys(keep.addresses + old.addresses))
    keep.notes = "\n".join(filter(None, [keep.notes, old.notes]))
    keep.last_activity = utcnow()
    await db.execute(
        update(Order)
        .where(Order.org_id == org, Order.customer_id == duplicate)
        .values(customer_id=primary, version=Order.version + 1)
    )
    await db.execute(
        update(Lead)
        .where(Lead.org_id == org, Lead.customer_id == duplicate)
        .values(customer_id=primary)
    )
    for model in (Comment, Attachment):
        await db.execute(
            update(model)
            .where(model.org_id == org, model.entity == "customer", model.entity_id == duplicate)
            .values(entity_id=primary)
        )
    # Preserve the original audit subjects. The activity feed follows the merge chain.
    await db.execute(
        update(Customer)
        .where(Customer.org_id == org, Customer.merged_into == old.id)
        .values(merged_into=primary)
    )
    await audit(db, actor, "customer.merged", "customer", primary, {"duplicate_id": str(duplicate)})
    await audit(
        db, actor, "customer.archived", "customer", duplicate, {"merged_into": str(primary)}
    )
    await db.flush()
    return keep
