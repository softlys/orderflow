"""Read models for the review queue. Catalog suggestions carry actual IDs and current prices."""

import re
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import Row, Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.errors import missing
from app.db.models import Category, Customer, Equipment
from app.db.query import search

from .models import AIExtraction, Lead
from .rules import questions
from .schemas import Extraction, LeadPage, LeadView, Suggestion

type LeadRow = Row[Lead, AIExtraction, Customer]


def _term(value: str) -> str:
    return re.sub(r"[^\w -]", "", value.casefold().replace("ё", "е")).strip()[:60]


async def _catalog(
    db: AsyncSession, org_id: UUID, results: list[Extraction]
) -> dict[str, list[Equipment]]:
    terms = {_term(item.product) for result in results for item in result.items}
    terms.discard("")
    if not terms:
        return {}
    # Fetch the matching catalog once per page instead of querying for each lead and line.
    matches: dict[str, list[Equipment]] = {term: [] for term in terms}
    names = func.replace(Equipment.name, "ё", "е")
    filters = [search(term, names, Category.name, Equipment.sku) for term in sorted(terms)[:200]]
    rows = (
        await db.execute(
            select(Equipment, Category.name)
            .join(Category, Category.id == Equipment.category_id)
            .where(
                Equipment.org_id == org_id,
                Category.org_id == org_id,
                Equipment.status == "available",
                Equipment.quantity > Equipment.damaged,
                or_(*filters),
            )
            .order_by(Equipment.name, Equipment.id)
            .limit(2000)
        )
    ).all()
    for product, category in rows:
        key = _term(product.name) + " " + _term(category) + " " + _term(product.sku)
        for word, options in matches.items():
            if len(options) < 3 and word in key:
                options.append(product)
    return matches


async def _views(db: AsyncSession, actor: Actor, rows: Sequence[LeadRow]) -> list[LeadView]:
    results = [Extraction.model_validate(details.data) for _, details, _ in rows]
    catalog = await _catalog(db, actor.org_id, results)
    views = []
    for (lead, details, customer), result in zip(rows, results, strict=True):
        suggestions = [
            Suggestion(
                product=item.product,
                equipment_id=option.id,
                name=option.name,
                sku=option.sku,
                daily_rate=option.daily_rate,
                quantity=item.quantity,
            )
            for item in result.items
            for option in catalog.get(_term(item.product), [])
        ]
        views.append(
            LeadView(
                id=lead.id,
                created_at=lead.created_at,
                source=lead.source,
                message=lead.message,
                customer_id=lead.customer_id,
                customer_name=(
                    f"{customer.name} {customer.last_name}".strip() if customer else None
                ),
                manager_id=lead.manager_id,
                status=lead.status,
                provider=details.provider,
                warning=lead.warning,
                extraction=result,
                questions=questions(result),
                draft_reply=lead.draft_reply,
                suggestions=suggestions,
                order_id=lead.order_id,
                input_tokens=details.input_tokens,
                output_tokens=details.output_tokens,
            )
        )
    return views


def _base_query(org_id: UUID) -> Select[Lead, AIExtraction, Customer]:
    return (
        select(Lead, AIExtraction, Customer)
        .join(AIExtraction, (AIExtraction.org_id == org_id) & (AIExtraction.lead_id == Lead.id))
        .outerjoin(Customer, (Customer.org_id == org_id) & (Customer.id == Lead.customer_id))
        .where(Lead.org_id == org_id)
    )


async def lead_detail(db: AsyncSession, actor: Actor, lead_id: UUID) -> LeadView:
    actor.require("leads")
    row = (await db.execute(_base_query(actor.org_id).where(Lead.id == lead_id))).one_or_none()
    if row is None:
        raise missing()
    return (await _views(db, actor, [row]))[0]


async def list_leads(
    db: AsyncSession,
    actor: Actor,
    page: int,
    size: int,
    q: str,
    status: str | None,
) -> LeadPage:
    actor.require("leads")
    query = _base_query(actor.org_id)
    if status:
        query = query.where(Lead.status == status)
    if q:
        query = query.where(search(q, Lead.message, Customer.name, Customer.last_name))
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    records = (
        await db.execute(
            query.order_by(Lead.created_at.desc(), Lead.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
    ).all()
    return LeadPage(
        items=await _views(db, actor, records), total=total or 0, page=page, page_size=size
    )
