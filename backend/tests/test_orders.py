import asyncio
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from httpx import AsyncClient, Response

from app.core.errors import DomainError
from app.modules.inventory.capacity import peak
from app.modules.orders.pricing import order_total, rental_price

API = "/api/v1"
ORDERS = API + "/orders"
EQUIPMENT = API + "/equipment"


def ok(r: Response) -> dict:
    assert r.is_success, r.text
    return r.json()


def idem() -> dict:
    return {"Idempotency-Key": str(uuid4())}


async def setup(c: AsyncClient, quantity: int = 1) -> dict:
    customer = ok(await c.post(API + "/customers", json={"name": "Test", "phone": "89995554433"}))
    item = ok(
        await c.post(
            EQUIPMENT,
            json=dict(
                name="Generator",
                sku="GEN",
                category="Power",
                quantity=quantity,
                daily_rate="100.22",
                weekly_rate="600.00",
                deposit="1000.20",
            ),
        )
    )
    return dict(
        customer_id=customer["id"],
        start_date=str(date.today() + timedelta(days=1)),
        end_date=str(date.today() + timedelta(days=4)),
        items=[dict(equipment_id=item["id"], quantity=quantity)],
    )


async def move(c: AsyncClient, o: dict, status: str, **kwargs) -> Response:
    return await c.post(
        f"{ORDERS}/{o['id']}/transition", json=dict(version=o["version"], status=status, **kwargs)
    )


def test_weekly_cap_and_non_overlapping_stock() -> None:
    assert [rental_price(Decimal("10.55"), Decimal("60"), d) for d in (1, 6, 7, 9)] == [
        Decimal("10.55"),
        60,
        60,
        Decimal("81.1"),
    ]
    assert order_total(Decimal("20.55"), Decimal("5.01"), Decimal("2.54")) == Decimal("18.08")
    with pytest.raises(DomainError):
        order_total(Decimal(3), Decimal(4), Decimal(0))
    with pytest.raises(DomainError):
        rental_price(Decimal(1), Decimal(2), 0)
    d = [date(2026, 1, i) for i in range(1, 6)]
    assert peak([(d[0], d[2], 3), (d[2], d[4], 3), (d[1], d[4], 1)]) == 4


async def test_concurrent_requests_and_supervised_duplicate(
    auth: AsyncClient, other: AsyncClient
) -> None:
    data = await setup(auth)
    headers = idem()
    responses = await asyncio.gather(
        *(auth.post(ORDERS, json=data, headers=headers) for _ in range(5))
    )
    orders = [ok(r) for r in responses]
    assert len(set(o["id"] for o in orders)) == 1
    assert (
        await auth.post(ORDERS, json={**data, "discount": "1.00"}, headers=headers)
    ).status_code == 409
    assert (await other.post(ORDERS, json=data, headers=headers)).status_code == 404
    first = orders[0]
    assert first["number"].endswith("000001")
    path = ORDERS + "/" + first["id"]
    assert (await other.get(path)).status_code == 404
    assert (await other.get(EQUIPMENT + "/" + data["items"][0]["equipment_id"])).status_code == 404
    assert (await other.get(ORDERS)).json()["total"] == 0
    second = ok(await auth.post(path + "/copy", json=data, headers=idem()))
    assert second["possible_duplicate_id"] == first["id"]
    assert (await move(auth, second, "confirmed")).status_code == 409
    second = ok(
        await auth.post(
            ORDERS + "/" + second["id"] + "/review", json={"version": second["version"]}
        )
    )
    assert not second["possible_duplicate_id"]
    results = await asyncio.gather(move(auth, first, "confirmed"), move(auth, second, "confirmed"))
    assert sorted(x.status_code for x in results) == [200, 409]
    winner = next(x.json() for x in results if x.is_success)
    assert (await auth.get(EQUIPMENT)).json()["items"][0]["available"] == 1
    assert (
        await auth.get(EQUIPMENT, params={"start": data["start_date"], "end": data["end_date"]})
    ).json()["items"][0]["available"] == 0
    assert (await move(auth, winner, "cancelled")).status_code == 409
    assert ok(await move(auth, winner, "cancelled", reason="QA"))["status"] == "cancelled"
    assert (
        await auth.get(EQUIPMENT, params={"start": data["start_date"], "end": data["end_date"]})
    ).json()["items"][0]["available"] == 1


async def test_competing_edits_and_rental_workflow(auth: AsyncClient) -> None:
    data = await setup(auth, 2)
    item = data["items"][0]["equipment_id"]
    me = ok(await auth.get(API + "/auth/me"))
    order = ok(await auth.post(ORDERS, headers=idem(), json=data))
    path = ORDERS + "/" + order["id"]
    assert Decimal(order["total"]) == Decimal("601.32")
    assert Decimal(order["deposit"]) == Decimal("2000.40")
    assert (await move(auth, order, "issued")).status_code == 409
    edits = await asyncio.gather(
        *(
            auth.put(path, json={**data, "version": order["version"], "discount": str(i)})
            for i in [3, 5]
        )
    )
    assert sorted(x.status_code for x in edits) == [200, 409]
    order = next(x.json() for x in edits if x.is_success)
    order = ok(await move(auth, order, "confirmed"))
    unavailable = await auth.put(
        EQUIPMENT + "/" + item,
        json=dict(name="Generator", sku="GEN", category="Power", quantity=1, daily_rate="20"),
    )
    assert unavailable.status_code == 409
    order = ok(
        await auth.post(
            path + "/assign", json=dict(version=order["version"], assignee_id=me["member_id"])
        )
    )
    assert order["status"] == "assigned" and len(order["tasks"]) == 1
    for status in ("preparing", "ready", "issued", "awaiting_return"):
        order = ok(await move(auth, order, status))
    assert len(order["history"]) == 7
    rental = API + "/rentals/" + order["id"]
    order = ok(
        await auth.post(
            rental + "/extend",
            json={"version": order["version"], "end_date": str(date.today() + timedelta(days=7))},
        )
    )
    assert order["days"] == 6
    row = dict(equipment_id=item, quantity=1, damaged=1)
    order = ok(
        await auth.post(rental + "/return", json={"version": order["version"], "items": [row]})
    )
    assert order["status"] == "awaiting_return" and order["items"][0]["returned"] == 1
    assert (
        await auth.post(
            rental + "/return",
            json={"version": order["version"], "items": [{**row, "quantity": 2}]},
        )
    ).status_code == 409
    order = ok(await move(auth, order, "returned"))
    assert ok(await auth.get(EQUIPMENT + "/" + item))["available"] == 1
    assert (
        ok(
            await auth.post(EQUIPMENT + "/" + item + "/service", json={"quantity": 1, "note": "ок"})
        )["available"]
        == 2
    )
    assert ok(await move(auth, order, "completed"))["status"] == "completed"
    assert (await auth.get(API + "/reservations")).json()[0]["returned"] == 2


async def test_accounting_preserves_separate_balances(
    auth: AsyncClient, other: AsyncClient
) -> None:
    data = await setup(auth)
    order = ok(await auth.post(ORDERS, headers=idem(), json=data))
    path = ORDERS + "/" + order["id"]

    async def pay(kind, amount, headers=None):
        return await auth.post(
            path + "/payments", json={"kind": kind, "amount": amount}, headers=headers or idem()
        )

    key = idem()
    p = ok(await pay("payment", "60.22", key))
    assert ok(await pay("payment", "60.22", key))["id"] == p["id"]
    assert ok(await auth.get(path))["payment_status"] == "partial"
    assert (await pay("payment", "300")).status_code == 409
    assert ok(await pay("payment", "240.44"))
    assert ok(await auth.get(path))["payment_status"] == "paid"
    ok(await pay("deposit", "500.00"))
    ok(await pay("deposit_return", "100.00"))
    refund = ok(await pay("refund", "250"))
    void = API + "/payments/" + p["id"] + "/void"
    assert (await other.post(void, json={"reason": "QA"})).status_code == 404
    assert (await auth.post(void, json={"reason": "QA"})).status_code == 409
    updated = ok(await auth.get(path))
    assert Decimal(updated["deposit_held"]) == 400 and Decimal(updated["paid"]) == Decimal("50.66")
    assert (
        await auth.post(API + "/payments/" + refund["id"] + "/void", json={"reason": "QA"})
    ).is_success
    assert ok(await auth.get(path))["payment_status"] == "paid"
