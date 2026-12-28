from io import BytesIO

from httpx import AsyncClient
from openpyxl import load_workbook
from test_orders import API, ORDERS, idem, ok, setup


async def test_reports_follow_payments_and_tenant(auth: AsyncClient, other: AsyncClient) -> None:
    data = await setup(auth)
    order = ok(await auth.post(ORDERS, json=data, headers=idem()))
    for kind, amount in [("payment", "60.22"), ("deposit", "500.00"), ("refund", "20.00")]:
        ok(
            await auth.post(
                ORDERS + "/" + order["id"] + "/payments",
                headers=idem(),
                json={"kind": kind, "amount": amount},
            )
        )
    summary = ok(await auth.get(API + "/analytics"))
    assert summary["metrics"]["revenue"] == "40.22"
    assert summary["metrics"]["deposits"] == "500.00"
    assert summary["series"][-1]["orders"] == 1
    assert summary["metrics"]["confirmed"] == "0.00"
    assert ok(await other.get(API + "/analytics"))["metrics"]["orders"] == 0
    for subject in ("orders", "analytics", "equipment", "customers", "tasks"):
        path = f"{API}/exports/{subject}"
        report = await auth.get(path)
        assert report.status_code == 200
        sheet = load_workbook(BytesIO(report.content)).active
        assert sheet.freeze_panes == "B2" and sheet.auto_filter.ref
        csv = await other.get(path + "?format=csv")
        assert csv.is_success and order["number"] not in csv.text
    ok(await auth.post(API + "/customers", json={"name": "=1+1", "phone": "+70000000000"}))
    assert "'=1+1" in (await auth.get(API + "/exports/customers?format=csv")).text


async def test_settings_search_alerts_and_attachments(
    auth: AsyncClient, other: AsyncClient
) -> None:
    data = await setup(auth)
    order = ok(await auth.post(ORDERS, json=data, headers=idem()))
    path = API + "/organizations/current"
    assert (await auth.patch(path, json={"currency": "USD"})).status_code == 409
    assert (await auth.patch(path, json={"timezone": "Invalid/Zone"})).status_code == 422
    updated = ok(await auth.patch(path, json={"features": {"imports": False}, "accent": "#221144"}))
    assert not updated["features"]["imports"]
    assert (await auth.get(API + "/imports")).status_code == 403
    assert ok(await auth.get(API + "/search?q=GEN"))["equipment"][0]["sku"] == "GEN"
    assert ok(await auth.get(API + "/notifications?status=unread"))["total"] >= 1
    assert ok(await auth.post(API + "/notifications/read", json={}))["count"] >= 1
    assert ok(await auth.get(API + "/notifications?status=unread"))["total"] == 0
    assert ok(await auth.put(API + "/settings/notifications", json={"web": False}))["web"] is False
    assert not ok(await auth.get(API + "/settings/notifications"))["web"]
    target = API + "/activity/order/" + order["id"]
    ok(await auth.post(target + "/comments", json={"body": "Проверка", "internal": True}))
    assert ok(await auth.get(target))["comments"][0]["internal"]
    for filename in ["../bad.png", "bad.pdf", "bad.exe", "bad.jpg"]:
        result = await auth.post(target + "/attachments", files={"file": (filename, b"fake")})
        assert result.status_code in {415, 422}
    content = b"%PDF-1.6\n%%EOF"
    file = ok(await auth.post(target + "/attachments", files={"file": ("order.pdf", content)}))
    url = API + "/attachments/" + file["id"]
    assert (await auth.get(url)).content == content
    assert (await other.get(url)).status_code == 404
    assert (await other.get(target)).status_code == 404
    assert ok(await auth.get(API + "/audit"))["total"] > 0
