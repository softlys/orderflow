from uuid import uuid4

import pytest
from httpx import AsyncClient

from app.modules.customers.schemas import normalize_email, normalize_phone

BASE = "/api/v1/customers"


@pytest.mark.parametrize(
    ("phone", "expected"),
    [
        ("8 (900) 555-21-99", "+79005552199"),
        ("900 555 2199", "+79005552199"),
        ("+49 1234 567891", "+491234567891"),
    ],
)
def test_normalization(phone: str, expected: str) -> None:
    assert normalize_phone(phone) == expected
    assert normalize_email("  TEST@example.com ") == "test@example.com"
    with pytest.raises(ValueError):
        normalize_phone("abc+" + phone)


async def test_customer_crud_and_tenant_guards(auth: AsyncClient, other: AsyncClient) -> None:
    data = {"name": "Павел", "email": "A@example.com", "phone": "+79001112233", "tags": ["vip"]}
    a = (await auth.post(BASE, json=data)).json()
    assert a["email"] == "a@example.com"
    path = f"{BASE}/{a['id']}"
    assert (await auth.get(BASE, params={"q": "павел", "tag": "vip"})).json()["total"] == 1
    assert (await other.get(BASE)).json()["total"] == 0
    assert (await other.get(path)).status_code == 404
    assert (await other.put(path, json=data)).status_code == 404
    assert (
        await other.post(BASE + "/bulk", json={"ids": [a["id"]], "status": "archived"})
    ).status_code == 404
    assert (await auth.put(path, json={**data, "company": "Аренда"})).json()["company"] == "Аренда"
    assert (await auth.post(BASE, json={**data, "manager_id": str(uuid4())})).status_code == 404
    b = (await auth.post(BASE, json={**data, "tags": ["pro"]})).json()
    assert [r["id"] for r in (await auth.get(path + "/duplicates")).json()] == [b["id"]]
    result = await auth.post(path + "/merge", json={"duplicate_id": b["id"]})
    assert result.json()["tags"] == ["vip", "pro"]
    assert (await auth.get(BASE)).json()["total"] == 1
    assert (await auth.post(BASE + "/bulk", json={"ids": [a["id"]], "status": "archived"})).json()[
        "count"
    ] == 1
    assert (await auth.get(BASE, params={"status": "archived"})).json()["total"] == 1
