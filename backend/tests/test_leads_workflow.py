import asyncio
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.config import settings
from app.core.errors import DomainError
from app.db.models import Customer, Order
from app.db.session import Session
from app.modules.leads import analysis, service
from app.modules.leads.models import AIUsage, Lead
from app.modules.leads.providers import Analysis, ProviderFailure, Suggestions
from app.modules.leads.rules import extract

API = "/api/v1"
REQUEST = "Нужно три генератора на пять дней с доставкой в пятницу. Бюджет до 50 тысяч рублей."


async def test_review_order_and_local_crm_from_the_same_live_catalog(
    auth: httpx.AsyncClient,
    other: httpx.AsyncClient,
) -> None:
    assert (await auth.get(API + "/ai")).json()["provider"] == "local"
    assert (await auth.post(API + "/ai/test")).json()["ok"]
    customer = (
        await auth.post(API + "/customers", json={"name": "Тест", "email": "qa@example.com"})
    ).json()
    equipment = (
        await auth.post(
            API + "/equipment",
            json={
                "name": "Генератор на 5 кВт",
                "category": "Энергия",
                "sku": "GN-1",
                "quantity": 5,
                "daily_rate": "2000",
                "deposit": "100",
            },
        )
    ).json()
    lead_request = {"message": REQUEST, "customer_id": customer["id"]}
    key = {"Idempotency-Key": str(uuid4())}
    result = await auth.post(API + "/leads", json=lead_request, headers=key)
    assert result.status_code == 201, result.text
    lead = result.json()
    assert lead["provider"] == "local" and lead["status"] == "review" and lead["order_id"] is None
    assert lead["customer_name"] == "Тест" and lead["manager_id"]
    assert Decimal(lead["extraction"]["budget"]) == 50000
    assert lead["suggestions"][0]["equipment_id"] == equipment["id"]
    assert lead["suggestions"][0]["daily_rate"] == "2000.00"
    assert (await auth.post(API + "/leads", json=lead_request, headers=key)).json()["id"] == lead[
        "id"
    ]
    assert (
        await auth.post(API + "/leads", json={"message": "Другой запрос"}, headers=key)
    ).status_code == 409
    path = f"{API}/leads/{lead['id']}"
    assert (await other.get(path)).status_code == 404
    assert (await other.get(API + "/leads")).json()["total"] == 0
    assert (await other.post(API + "/leads", json=lead_request)).status_code == 404
    assert (await auth.get(API + "/leads?q=ГЕНЕРАТОР&status=review")).json()["total"] == 1
    assert (await auth.get(API + "/orders")).json()["total"] == 0
    bad = await auth.patch(path, json={"extraction": lead["extraction"] | {"discount": "999"}})
    assert bad.status_code == 422
    review = lead["extraction"] | {"delivery_required": False, "missing_fields": ["fake"]}
    change = await auth.patch(
        path,
        json={
            "draft_reply": "Уточним удобную дату.",
            "extraction": review,
            "manager_id": lead["manager_id"],
        },
    )
    assert change.status_code == 200 and change.json()["draft_reply"] == "Уточним удобную дату."
    assert "fake" not in change.json()["extraction"]["missing_fields"]
    start = date.today() + timedelta(days=4)
    form = {
        "customer_id": customer["id"],
        "start_date": str(start),
        "end_date": str(start + timedelta(days=5)),
        "items": [{"equipment_id": equipment["id"], "quantity": 3}],
    }
    proposals = await asyncio.gather(*[auth.post(path + "/confirm", json=form) for _ in range(2)])
    assert all(r.status_code == 200 for r in proposals), [r.text for r in proposals]
    order_id = proposals[0].json()["order_id"]
    assert proposals[1].json()["order_id"] == order_id
    assert (await auth.patch(path, json={"draft_reply": "Повтор"})).status_code == 409
    assert (await auth.get(path)).json()["status"] == "converted"
    order = (await auth.get(f"{API}/orders/{order_id}")).json()
    assert order["source"] == "leadpilot" and order["status"] == "new"
    assert Decimal(order["total"]) == 30000 and Decimal(order["deposit"]) == 300
    crm_job = await auth.post(API + "/integrations/crm/sync", json={"order_id": order_id})
    assert crm_job.json()["status"] == "completed", crm_job.text
    async with Session() as db:
        assert (
            await db.scalar(
                select(func.count(Order.id)).where(Order.org_id == UUID(auth.headers["X-Org-ID"]))
            )
            == 1
        )


async def test_telegram_customer_can_only_submit_own_message(
    db: AsyncSession, owner: Actor
) -> None:
    customer = Customer(org_id=owner.org_id, name="Демо", email="bot@example.com")
    db.add(customer)
    await db.flush()
    actor = replace(owner, role="customer", customer_id=customer.id)
    kwargs = {"source": "telegram", "external_id": "tg:1"}
    first = await service.create_lead(db, actor, REQUEST, customer_id=customer.id, **kwargs)
    duplicate = await service.create_lead(db, actor, REQUEST, customer_id=customer.id, **kwargs)
    assert duplicate.id == first.id and first.source == "telegram"
    for fields in (
        {"customer_id": uuid4()},
        {"customer_id": customer.id, "manager_id": owner.member_id},
    ):
        with pytest.raises(DomainError) as denied:
            await service.create_lead(db, actor, REQUEST, source="telegram", **fields)
        assert denied.value.status == 403
    with pytest.raises(DomainError) as blocked:
        await service.create_lead(db, actor, REQUEST, customer_id=customer.id)
    assert blocked.value.status == 403
    with pytest.raises(DomainError):
        await service.create_lead(db, owner, " ")
    assert await db.scalar(select(func.count(Lead.id)).where(Lead.org_id == owner.org_id)) == 1


async def test_external_provider_bound_to_one_tenant_quota_and_token_accounting(
    db: AsyncSession,
    owner: Actor,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(settings, "ai_org_id", uuid4())
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("mock"))
    monkeypatch.setattr(settings, "ai_daily_limit", 2)
    assert analysis.configuration(owner).provider == "local"
    monkeypatch.setattr(settings, "ai_org_id", owner.org_id)

    async def remote(self: object, text: str, today: date, currency: str) -> Analysis:
        return Analysis(extract(text, today, currency), "openai", 80, 120)

    async def remote_header(
        self: object, headers: list[str], vocabulary: dict[str, str]
    ) -> Suggestions:
        assert headers == ["Первый контакт"] and "email" not in vocabulary.values()
        return Suggestions({"Первый контакт": "phone"}, "openai", 20, 15)

    monkeypatch.setattr(analysis.OpenAIProvider, "analyze", remote)
    monkeypatch.setattr(analysis.OpenAIProvider, "suggest", remote_header)
    result = await analysis.analyze(db, owner, REQUEST)
    assert result.provider == "openai" and result.input_tokens == 80
    guess = await analysis.suggest_headers(
        db,
        owner,
        "customers",
        ["Первый контакт", "Email"],
        {"Email": "email"},
    )
    assert guess.provider == "openai" and guess.mapping["Первый контакт"] == "phone"
    blocked = await analysis.analyze(db, owner, REQUEST)
    assert blocked.provider == "local" and "лимит" in (blocked.warning or "")
    usage = await db.scalar(select(AIUsage).where(AIUsage.org_id == owner.org_id))
    assert usage and (usage.calls, usage.input_tokens, usage.output_tokens) == (2, 100, 135)


async def test_unavailable_or_disabled_provider_never_blocks_intake(
    db: AsyncSession,
    owner: Actor,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ai_provider", "anthropic")
    monkeypatch.setattr(settings, "ai_org_id", owner.org_id)
    monkeypatch.setattr(settings, "anthropic_api_key", SecretStr("mock"))

    async def unavailable(*args: object) -> Analysis:
        raise ProviderFailure

    monkeypatch.setattr(analysis.AnthropicProvider, "analyze", unavailable)
    result = await analysis.analyze(db, owner, REQUEST)
    assert result.provider == "local" and result.warning
    assert result.extraction.items[0].quantity == 3
    monkeypatch.setattr(settings, "ai_provider", "disabled")
    empty = await analysis.analyze(db, owner, REQUEST)
    assert empty.provider == "disabled" and empty.extraction.items == []
    assert not (await analysis.test_connection(owner))["ok"]
    assert (await analysis.suggest_headers(db, owner, "customers", ["Phone"], {})).mapping == {}
