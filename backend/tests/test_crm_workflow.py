import asyncio
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.errors import DomainError
from app.db.models import Comment, Order, OutboxEvent
from app.db.session import Session
from app.modules.crm import service
from app.modules.crm.configuration import configure
from app.modules.crm.models import CRMContact, CRMDeal, SyncJob
from app.modules.crm.providers import LocalCRMProvider
from app.modules.crm.schemas import ConnectionUpdate
from app.modules.customers.schemas import CustomerInput
from app.modules.customers.service import create_customer
from app.modules.inventory.schemas import EquipmentInput
from app.modules.inventory.service import create_equipment
from app.modules.orders.schemas import LineInput, OrderInput
from app.modules.orders.service import create_order, transition

URL = "/api/v1/integrations/crm"


async def _order(db: AsyncSession, owner: Actor) -> Order:
    customer = await create_customer(
        db, owner, CustomerInput(name="Демо", email="order@example.com")
    )
    item = await create_equipment(
        db,
        owner,
        EquipmentInput(
            name="Свет",
            sku="LT",
            category="Сцена",
            daily_rate=Decimal("1000.20"),
            quantity=10,
        ),
    )
    form = OrderInput(
        customer_id=customer.id,
        items=[LineInput(equipment_id=item.id, quantity=2)],
        start_date=owner.today + timedelta(days=2),
        end_date=owner.today + timedelta(days=4),
    )
    return await create_order(db, owner, form, str(uuid4()))


async def test_local_sync_reuses_external_keys_and_keeps_internal_comments_private(
    auth: httpx.AsyncClient,
    other: httpx.AsyncClient,
) -> None:
    org = UUID(auth.headers["X-Org-ID"])
    me = (await auth.get("/api/v1/auth/me")).json()
    assert (await auth.get(URL)).json()["provider"] == "local"
    assert (await auth.post(URL + "/test")).json()["ok"]
    assert (await auth.put(URL, json={"fields": {"notes": "assignedById"}})).status_code == 422
    configured = await auth.put(
        URL,
        json={
            "stages": {"new": "INBOX"},
            "fields": {"number": "ufCrm123"},
            "responsible_id": 17,
        },
    )
    assert configured.status_code == 200 and configured.json()["stages"]["new"] == "INBOX"
    from app.core.access import get_actor

    async with Session.begin() as db:
        owner = await get_actor(db, org, UUID(me["member_id"]))
        order = await _order(db, owner)
        for text, internal in [("public comment", False), ("private comment", True)]:
            db.add(
                Comment(
                    org_id=org,
                    entity="order",
                    entity_id=order.id,
                    body=text,
                    internal=internal,
                    author=owner.name,
                )
            )
    data = {"order_id": str(order.id)}
    responses = await asyncio.gather(*[auth.post(URL + "/sync", json=data) for _ in range(2)])
    assert all(r.status_code == 200 and r.json()["status"] == "completed" for r in responses)
    assert responses[0].json()["external_id"] == responses[1].json()["external_id"]
    assert (await other.post(URL + "/sync", json=data)).status_code == 404
    assert (await other.get(URL + "/deals")).json()["total"] == 0
    assert (await other.get(URL + "/jobs")).json()["total"] == 0
    results = (await auth.get(URL + "/deals?q=демо&status=INBOX")).json()
    assert results["total"] == 1
    deal = results["items"][0]
    assert deal["order_id"] == str(order.id) and deal["amount"] == "4000.80"
    assert (await auth.get(URL + "/jobs?q=ORD")).json()["total"] == 2
    assert (await auth.post(URL + f"/jobs/{responses[0].json()['id']}/retry")).status_code == 409
    local = URL + f"/deals/{deal['id']}"
    assert (await other.patch(local, json={"stage": "WON"})).status_code == 404
    assert (await auth.patch(local, json={"stage": "CHECKED"})).json()["stage"] == "CHECKED"
    async with Session() as db:
        actual = await db.scalar(select(CRMDeal).where(CRMDeal.org_id == org))
        assert actual and actual.comments == "public comment" and actual.responsible_id == 17
        assert actual.fields == {"ufCrm123": order.number}
        assert (
            await db.scalar(select(func.count(CRMContact.id)).where(CRMContact.org_id == org)) == 1
        )
        snapshot = await LocalCRMProvider(db, org).get_deal(actual.external_id)
        assert snapshot.stage == "CHECKED"
    changed = await auth.post(
        f"/api/v1/orders/{order.id}/transition",
        json={"status": "confirmed", "version": order.version},
    )
    assert changed.status_code == 200, changed.text
    assert (await auth.post(URL + "/sync", json=data)).json()["external_id"] == deal["external_id"]
    assert (await auth.get(URL + "/deals")).json()["items"][0]["stage"] == "CONFIRMED"


async def test_auto_sync_event_deduplicates_and_skips_foreign_tenant(
    db: AsyncSession,
    owner: Actor,
) -> None:
    await configure(db, owner, ConnectionUpdate(auto_sync=True))
    order = await _order(db, owner)
    await service.on_order_change(db, owner, order)
    events = (
        await db.scalars(
            select(OutboxEvent).where(
                OutboxEvent.org_id == owner.org_id, OutboxEvent.kind == "crm.sync"
            )
        )
    ).all()
    assert len(events) == 1
    payload = events[0].payload
    await service.run_sync(db, uuid4(), payload)
    job = await db.get(SyncJob, UUID(payload["job_id"]))
    assert job and job.status == "queued" and job.member_id is None
    existing = await service.manual_sync(db, owner, order.id)
    assert existing.id == job.id
    await service.run_sync(db, owner.org_id, payload)
    assert job.status == "completed" and job.attempts == 1
    await service.run_sync(db, owner.org_id, payload)
    assert job.attempts == 1
    await transition(db, owner, order.id, "confirmed", order.version)
    await configure(db, owner, ConnectionUpdate(auto_sync=False))
    pending = await db.scalar(
        select(SyncJob).where(SyncJob.org_id == owner.org_id, SyncJob.status == "queued")
    )
    assert pending
    await service.run_sync(db, owner.org_id, {"job_id": str(pending.id), "attempt": 0})
    assert pending.status == "failed"
    await configure(db, owner, ConnectionUpdate(auto_sync=True))
    retried = await service.retry(db, owner, pending.id)
    assert retried.status == "completed" and retried.attempts == 2
    with pytest.raises(DomainError) as err:
        await service.manual_sync(db, replace(owner, role="employee"), order.id)
    assert err.value.status == 403
    with pytest.raises(DomainError):
        await configure(db, replace(owner, role="manager"), ConnectionUpdate(auto_sync=False))


async def test_exhausted_worker_attempts_are_visible_and_payload_is_not_logged(
    db: AsyncSession,
    owner: Actor,
) -> None:
    await configure(db, owner, ConnectionUpdate(auto_sync=True))
    await _order(db, owner)
    job = await db.scalar(select(SyncJob).where(SyncJob.org_id == owner.org_id))
    assert job
    await service.on_failure(
        db, owner.org_id, {"job_id": str(job.id), "attempt": 0}, "raw private details"
    )
    assert job.status == "failed" and job.error and "private" not in job.error
