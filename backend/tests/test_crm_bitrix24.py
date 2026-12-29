"""Exercise the REST adapter against a stateful HTTP server mounted inside ASGI."""

import asyncio
import time
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from typing import Any
from urllib.parse import urlencode
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.config import settings
from app.core.errors import DomainError
from app.db.base import utcnow
from app.db.models import Order, OutboxEvent
from app.db.session import Session
from app.modules.crm import service
from app.modules.crm.bitrix24 import Bitrix24Provider, _public_host, _throttle
from app.modules.crm.configuration import configure, webhook_host
from app.modules.crm.models import SyncJob
from app.modules.crm.providers import ContactSpec, CRMError, DealSpec
from app.modules.crm.schemas import ConnectionUpdate
from app.modules.crm.webhooks import accept_event
from app.modules.customers.schemas import CustomerInput
from app.modules.customers.service import create_customer
from app.modules.inventory.schemas import EquipmentInput
from app.modules.inventory.service import create_equipment
from app.modules.leads.models import Lead
from app.modules.leads.service import confirm_lead
from app.modules.orders.schemas import LineInput, OrderInput
from app.modules.orders.service import create_order
from app.workers.worker import process_one

HOST = "orderflow-test.bitrix24.com"
EVENTS = "/api/v1/integrations/bitrix24/events"
type Data = dict[str, Any]


class Portal:
    """A private in-memory Bitrix24 HTTP contract, including ambiguous delivery."""

    def __init__(self) -> None:
        self.api = FastAPI()
        self.api.post("/rest/{user_id}/{key}/{method}")(self.exchange)
        self.token = uuid4().hex
        self.secret = SecretStr(f"https://{HOST}/rest/1/{self.token}/")
        self.request_log: list[tuple[str, Data]] = []
        self.records: dict[int, dict[int, Data]] = {2: {}, 3: {}}
        self.next_error: int | None = None
        self.lose_first_add = False
        self.duplicates: list[int] = []

    async def exchange(self, user_id: int, key: str, method: str, request: Request) -> JSONResponse:
        assert key == self.token and user_id == 1
        data = await request.json()
        self.request_log.append((method, data))
        if self.next_error:
            status = self.next_error
            self.next_error = None
            return JSONResponse(
                {
                    "error": "OPERATION_TIME_LIMIT" if status == 429 else "ACCESS_DENIED",
                    "error_description": self.token,
                },
                status_code=status,
            )
        if method == "crm.duplicate.findbycomm":
            assert data["entity_type"] == "CONTACT" and data["type"] in {"PHONE", "EMAIL"}
            return JSONResponse({"result": {"CONTACT": self.duplicates} if self.duplicates else []})
        entity = data["entityTypeId"]
        bucket = self.records[entity]
        if method == "crm.item.fields":
            return JSONResponse({"result": {"fields": {"stageId": {"type": "string"}}}})
        if method == "crm.item.list":
            query = data["filter"]
            match = [
                {"id": pk}
                for pk, record in bucket.items()
                if record.get("originatorId") == query["=originatorId"]
                and record.get("originId") == query["=originId"]
            ]
            return JSONResponse({"result": {"items": match}})
        if method == "crm.item.add":
            pk = 100 + len(bucket)
            bucket[pk] = {"id": pk, **data["fields"]}
            if entity == 2 and self.lose_first_add:
                self.lose_first_add = False
                return JSONResponse({"error": "GATEWAY_TIMEOUT"}, status_code=504)
        else:
            pk = data["id"]
            assert pk in bucket
            assert method in {"crm.item.update", "crm.item.get"}
            if method == "crm.item.update":
                bucket[pk].update(data["fields"])
        return JSONResponse({"result": {"item": bucket[pk]}})

    def provider(self, org_id: UUID) -> Bitrix24Provider:
        return Bitrix24Provider(org_id, self.secret, transport=httpx.ASGITransport(app=self.api))

    def enable(self, monkeypatch: pytest.MonkeyPatch, org_id: UUID) -> None:
        monkeypatch.setattr(settings, "crm_provider", "bitrix24")
        monkeypatch.setattr(settings, "bitrix24_org_id", org_id)
        monkeypatch.setattr(settings, "bitrix24_webhook", self.secret)
        monkeypatch.setattr(settings, "bitrix24_member_id", "mock-account")
        monkeypatch.setattr(settings, "bitrix24_event_token", SecretStr(self.token))
        monkeypatch.setattr(service, "Bitrix24Provider", lambda org, key: self.provider(org))

    def event(self, external: str = "100") -> dict[str, str]:
        return {
            "event": "ONCRMDEALUPDATE",
            "auth[domain]": HOST,
            "auth[application_token]": self.token,
            "auth[member_id]": "mock-account",
            "data[FIELDS][ID]": external,
            "ts": str(int(time.time())),
        }


def _specs() -> tuple[ContactSpec, DealSpec]:
    contact = ContactSpec(uuid4(), "Тест", "Клиент", "+70000000001", "qa@example.com", None)
    deal = DealSpec(
        uuid4(),
        "ORD-2026-000001",
        Decimal("2050.10"),
        "RUB",
        "NEW",
        "Позвонить перед доставкой",
        7,
        {"ufCrm123": "E-001"},
        None,
    )
    return contact, deal


async def test_real_json_contract_updates_and_reconciles_a_lost_add_response() -> None:
    portal = Portal()
    client = portal.provider(uuid4())
    await client.test()
    contact, deal = _specs()
    portal.lose_first_add = True
    with pytest.raises(CRMError) as failure:
        await client.sync(contact, deal)
    assert failure.value.temporary
    contact_id, deal_id = await client.sync(contact, deal)
    assert (contact_id, deal_id) == ("100", "100")
    assert len(portal.records[2]) == 1 and len(portal.records[3]) == 1
    assert (
        sum(
            1
            for method, body in portal.request_log
            if method == "crm.item.add" and body["entityTypeId"] == 2
        )
        == 1
    )
    actual = portal.records[2][100]
    assert actual["opportunity"] == "2050.10" and actual["currencyId"] == "RUB"
    assert actual["comments"] == deal.comments and actual["assignedById"] == 7
    assert actual["ufCrm123"] == "E-001" and actual["contactIds"] == [100]
    await client.sync(
        replace(contact, external_id=contact_id, name="Новое имя"),
        replace(deal, external_id=deal_id, stage="WON"),
    )
    assert (await client.get_deal("100")).stage == "WON"
    assert portal.records[3][100]["name"] == "Новое имя"
    updates = [
        body
        for method, body in portal.request_log
        if method == "crm.item.update" and body["entityTypeId"] == 3
    ]
    assert all("fm" not in request["fields"] for request in updates)


async def test_duplicate_contacts_are_not_merged_and_errors_are_sanitized() -> None:
    portal = Portal()
    portal.duplicates = [51, 52]
    client = portal.provider(uuid4())
    with pytest.raises(CRMError, match="дубликаты"):
        await client.sync(*_specs())
    assert not portal.records[2] and not portal.records[3]
    for code in (401, 429, 503):
        portal.next_error = code
        with pytest.raises(CRMError) as failure:
            await client.test()
        assert portal.token not in str(failure.value)
        assert failure.value.temporary is (code != 401)
        if code == 429:
            assert failure.value.retry_after == 300


@pytest.mark.parametrize(
    "base",
    [
        "https://127.0.0.1",
        "http://example.bitrix24.com",
        "https://user@a.bitrix24.com",
        "https://a.bitrix24.com:8888",
        "https://a.bitrix24.com.example.com",
        "https://bitrix24.com",
        "https://a.bitrix24.com/path",
        "https://[::1]",
        "https://a.bitrix24.com?token=foo",
        "https://a.bitrix24.com#fragment",
    ],
)
def test_bad_hosts_and_webhook_paths_are_rejected(base: str) -> None:
    with pytest.raises(DomainError):
        webhook_host(SecretStr(base + "/rest/1/" + uuid4().hex))


async def test_dns_private_addresses_rejected_and_redis_rate_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def private(*args: object, **kwargs: object) -> list:
        return [(2, 1, 6, "", ("127.0.0.1", 443))]

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", private)
    with pytest.raises(CRMError, match="локальным"):
        await _public_host(HOST)
    monkeypatch.undo()
    host = uuid4().hex
    start = time.monotonic()
    await _throttle(host)
    await _throttle(host)
    assert time.monotonic() - start > 0.4


async def test_webhook_verification_deduplication_and_tenant_binding(
    auth: httpx.AsyncClient,
    other: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    portal = Portal()
    org_id = UUID(auth.headers["X-Org-ID"])
    portal.enable(monkeypatch, org_id)
    body = portal.event()
    for change in (
        {"auth[application_token]": "wrong"},
        {"auth[member_id]": "wrong"},
        {"auth[domain]": "evil.invalid"},
        {"ts": "0"},
        {"data[FIELDS][ID]": "not-ID"},
        {"event": "ONCRMCONTACTDELETE"},
    ):
        result = await auth.post(EVENTS, data=body | change)
        assert result.status_code == 403 and portal.token not in result.text
    assert (await auth.post(EVENTS, json=body)).status_code == 415
    for _ in range(2):
        assert (await auth.post(EVENTS, data=body)).status_code == 202
    jobs = (await auth.get("/api/v1/integrations/crm/jobs")).json()
    assert jobs["total"] == 1 and jobs["items"][0]["direction"] == "inbound"
    assert (await other.get("/api/v1/integrations/crm")).json()["provider"] == "disabled"
    assert (await other.get("/api/v1/integrations/crm/jobs")).json()["total"] == 0
    portal.records[2][100] = {
        "id": 100,
        "stageId": "NEW",
        "title": "Нужны два генератора на три дня",
    }
    async with Session.begin() as db:
        assert await process_one(db, org_id=org_id)
        lead = await db.scalar(select(Lead).where(Lead.org_id == org_id))
        assert lead and lead.status == "review" and lead.source == "bitrix24"
        assert not await db.scalar(select(Order.id).where(Order.org_id == org_id))


async def test_converted_inbound_deal_reuses_id_and_status_change_does_not_loop(
    db: AsyncSession,
    owner: Actor,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    portal = Portal()
    portal.enable(monkeypatch, owner.org_id)
    portal.records[2][210] = {"id": 210, "stageId": "NEW", "title": "Два генератора на неделю"}
    await accept_event(db, urlencode(portal.event("210")).encode())
    assert await process_one(db, org_id=owner.org_id)
    lead = await db.scalar(select(Lead).where(Lead.org_id == owner.org_id))
    assert lead
    customer = await create_customer(
        db, owner, CustomerInput(name="Демо", email="order@example.com")
    )
    item = await create_equipment(
        db,
        owner,
        EquipmentInput(
            name="Генератор",
            sku="GN",
            category="Генераторы",
            daily_rate=Decimal("1000.20"),
            quantity=10,
        ),
    )
    form = OrderInput(
        customer_id=customer.id,
        items=[LineInput(equipment_id=item.id, quantity=2)],
        start_date=owner.today + timedelta(days=2),
        end_date=owner.today + timedelta(days=9),
    )
    converted = await confirm_lead(db, owner, lead.id, form)
    assert converted.order_id
    order = await db.get_one(Order, converted.order_id)
    assert order.source == "bitrix24" and order.crm_id == "210"
    await configure(db, owner, ConnectionUpdate(auto_sync=True))
    await service.manual_sync(db, owner, order.id)
    assert await process_one(db, org_id=owner.org_id)
    assert len(portal.records[2]) == 1
    portal.records[2][210]["stageId"] = "PREPAYMENT_INVOICE"
    changed = portal.event("210") | {"ts": str(int(time.time()) + 5)}
    await accept_event(db, urlencode(changed).encode())
    assert await process_one(db, org_id=owner.org_id)
    assert order.status == "confirmed"
    assert not await process_one(db, org_id=owner.org_id)
    assert (
        await db.scalar(
            select(func.count(SyncJob.id)).where(
                SyncJob.org_id == owner.org_id, SyncJob.direction == "outbound"
            )
        )
        == 1
    )


async def test_retry_after_is_honored_and_exhaustion_enters_failed_queue(
    db: AsyncSession,
    owner: Actor,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    portal = Portal()
    portal.enable(monkeypatch, owner.org_id)
    customer = await create_customer(db, owner, CustomerInput(name="Тест", phone="70000000001"))
    equipment = await create_equipment(
        db,
        owner,
        EquipmentInput(
            name="Шатёр",
            sku="T1",
            category="События",
            quantity=3,
            daily_rate=Decimal("200"),
        ),
    )
    form = OrderInput(
        customer_id=customer.id,
        items=[LineInput(equipment_id=equipment.id, quantity=1)],
        start_date=owner.today,
        end_date=owner.today + timedelta(days=1),
    )
    order = await create_order(db, owner, form, str(uuid4()))
    job = await service.manual_sync(db, owner, order.id)
    portal.next_error = 429
    assert await process_one(db, org_id=owner.org_id)
    assert job.attempts == 1 and job.status == "queued"
    pending = await db.scalar(
        select(OutboxEvent).where(
            OutboxEvent.org_id == owner.org_id, OutboxEvent.status == "pending"
        )
    )
    assert pending and pending.available_at - pending.created_at >= timedelta(seconds=299)
    for _ in range(4):
        portal.next_error = 503
        assert await process_one(db, org_id=owner.org_id, now=utcnow() + timedelta(hours=1))
    assert job.attempts == 5 and job.status == "failed"
    assert job.error and portal.token not in job.error
    await service.retry(db, owner, job.id)
    assert await process_one(db, org_id=owner.org_id)
    assert job.status == "completed" and job.attempts == 6 and order.crm_id
