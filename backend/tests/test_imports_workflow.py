"""PostgreSQL and HTTP integration. Each handler invocation gets a separate transaction."""

import asyncio
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.errors import DomainError
from app.db.models import Customer, Equipment, Order, OutboxEvent
from app.db.session import Session
from app.modules.imports import service
from app.modules.imports.models import ImportJob, ImportRow
from app.modules.imports.schemas import ValidationInput

EXAMPLES = Path(__file__).parents[2] / "examples"
URL = "/api/v1/imports"
type Data = dict[str, Any]


async def _preview(
    client: httpx.AsyncClient,
    file: str,
    entity: str = "customers",
    *,
    data: bytes | None = None,
    sheet: str | None = None,
) -> Data:
    form = {"entity": entity}
    if sheet:
        form["sheet"] = sheet
    result = await client.post(
        URL + "/preview", data=form, files={"file": (file, data or (EXAMPLES / file).read_bytes())}
    )
    assert result.status_code == 200, result.text
    return result.json()


async def _validate(client: httpx.AsyncClient, preview: Data, mode: str = "create") -> Data:
    result = await client.post(
        f"{URL}/preview/{preview['id']}/validate",
        json={"mapping": preview["mapping"], "mode": mode},
    )
    assert result.status_code == 200, result.text
    return result.json()


async def _run(client: httpx.AsyncClient, job_id: str) -> Data:
    org_id = UUID(client.headers["X-Org-ID"])
    processed: set[UUID] = set()
    for _ in range(24):
        async with Session.begin() as db:
            job = await db.get(ImportJob, UUID(job_id))
            assert job and job.org_id == org_id
            if job.status in {"ready", "completed"}:
                break
            event = await db.scalar(
                select(OutboxEvent).where(
                    OutboxEvent.org_id == org_id,
                    OutboxEvent.kind == "imports.run",
                    OutboxEvent.payload["job_id"].astext == job_id,
                    OutboxEvent.id.not_in(processed),
                    OutboxEvent.payload["offset"].astext == str(job.processed),
                    OutboxEvent.payload["step"].astext
                    == ("validate" if job.status == "validating" else "apply"),
                )
            )
            assert event is not None
            processed.add(event.id)
            await service.run_import(db, uuid4(), event.payload)
            before = job.processed
            await service.run_import(db, org_id, event.payload)
            checkpoint = job.processed
            assert checkpoint > before
            await service.run_import(db, org_id, event.payload)
            assert job.processed == checkpoint
    else:
        pytest.fail("Import did not advance to its next terminal state")
    response = await client.get(f"{URL}/{job_id}")
    assert response.status_code == 200
    return response.json()


async def _confirm(client: httpx.AsyncClient, job: Data) -> Data:
    result = await client.post(f"{URL}/{job['id']}/confirm", json={})
    assert result.status_code == 202, result.text
    assert result.json()["status"] == "queued"
    return await _run(client, job["id"])


async def test_xlsx_partial_errors_report_and_tenant_boundaries(
    auth: httpx.AsyncClient,
    other: httpx.AsyncClient,
) -> None:
    preview = await _preview(auth, "customers_errors.xlsx")
    assert preview["header_row"] == 3 and preview["total"] == 6
    validated = await _validate(auth, preview)
    assert validated["status"] == "ready" and validated["valid"] == 2 and validated["invalid"] == 4
    assert [r["row"] for r in validated["errors"]] == [5, 6, 7, 8]
    base = f"{URL}/{preview['id']}"
    for path in (base, base + "/errors", base + "/errors.xlsx"):
        assert (await other.get(path)).status_code == 404
    assert (await other.post(base + "/confirm", json={})).status_code == 404
    assert (await other.get(URL)).json()["total"] == 0
    sample = (await auth.get(base + "/errors?page=2&size=2")).json()
    assert sample["total"] == 4 and len(sample["items"]) == 2
    partial = await _confirm(auth, validated)
    assert partial["status"] == "completed"
    assert (partial["created"], partial["skipped"], partial["processed"]) == (2, 4, 6)
    book = load_workbook(BytesIO((await auth.get(base + "/errors.xlsx")).content))
    assert book.active and book.active["A2"].value == 5
    assert book.active["C2"].value == "нет номера"
    assert len((await auth.get(URL + "?q=ERRORS&status=completed")).json()["items"]) == 1
    assert (await auth.get("/api/v1/customers")).json()["total"] == 2
    assert (await other.get("/api/v1/customers")).json()["total"] == 0
    repeated = await _preview(auth, "customers_errors.xlsx")
    assert repeated["duplicate_id"] == preview["id"]
    await _validate(auth, repeated, "upsert")
    assert (await auth.post(f"{URL}/{repeated['id']}/confirm")).status_code == 409
    assert (await auth.post(base + "/confirm")).json()["status"] == "completed"


async def test_csv_dry_run_manual_mapping_template_and_duplicates(auth: httpx.AsyncClient) -> None:
    preview = await _preview(
        auth,
        "custom.csv",
        data=(
            "Контрагент;Телифон;Почта\nДемо;8 000 000-01-02;Demo@EXAMPLE.COM\n"
            "Демо 2;+7 000 000-01-02;\nДемо 3;;demo@example.com"
        ).encode("cp1251"),
    )
    suggested = (await auth.post(f"{URL}/preview/{preview['id']}/suggest", json={})).json()
    assert suggested["provider"] == "local" and suggested["mapping"]["Телифон"] == "phone"
    preview["mapping"] = {"Контрагент": "name", "Телифон": "phone", "Почта": "email"}
    body = {"name": "Демо", "entity": "customers", "mapping": preview["mapping"]}
    for _ in range(2):
        save = await auth.post(URL + "/templates", json=body)
        assert save.status_code == 200, save.text
    templates = (await auth.get(URL + "/templates?entity=customers")).json()
    assert len(templates) == 1 and templates[0]["mapping"] == preview["mapping"]
    check = await _validate(auth, preview, "validate")
    assert check["valid"] == 1 and check["duplicates"] == 2
    assert (await auth.post(f"{URL}/{check['id']}/confirm")).status_code == 409
    assert (await auth.get("/api/v1/customers")).json()["total"] == 0
    saved = await _confirm(auth, await _validate(auth, preview, "skip"))
    assert saved["created"] == 1 and saved["skipped"] == 2
    client = (await auth.get("/api/v1/customers")).json()["items"][0]
    assert client["phone"] == "+70000000102" and client["email"] == "demo@example.com"


async def test_update_upsert_conflict_and_stale_record(auth: httpx.AsyncClient) -> None:
    customer = (
        await auth.post(
            "/api/v1/customers",
            json={
                "name": "До",
                "email": "demo@example.com",
                "phone": "70000000001",
                "company": "Сохраняется",
            },
        )
    ).json()
    body = b"Name,Email\nAfter,demo@example.com\nSecond,second@example.com\n"
    preview = await _preview(auth, "edit.csv", data=body)
    updating = await _validate(auth, preview, "update")
    assert updating["valid"] == 1 and updating["invalid"] == 1
    upsert = await _validate(auth, preview, "upsert")
    assert upsert["valid"] == 2
    done = await _confirm(auth, upsert)
    assert done["updated"] == 1 and done["created"] == 1
    current = (await auth.get(f"/api/v1/customers/{customer['id']}")).json()
    assert current["name"] == "After" and current["company"] == "Сохраняется"
    stale = await _preview(auth, "next.csv", data=b"Name,Email\nOld,demo@example.com\n")
    await _validate(auth, stale, "update")
    await auth.put(
        f"/api/v1/customers/{customer['id']}",
        json={
            "name": "Manual",
            "email": "demo@example.com",
            "phone": "70000000001",
        },
    )
    result = await _confirm(auth, stale)
    assert result["invalid"] == 1 and result["updated"] == 0
    assert (await auth.get(f"/api/v1/customers/{customer['id']}")).json()["name"] == "Manual"
    mixed = await _preview(
        auth, "mixed.csv", data=b"Name,Email,Phone\nUnsafe,second@example.com,70000000001"
    )
    report = await _validate(auth, mixed, "upsert")
    assert report["valid"] == 0 and "несколько" in report["errors"][0]["message"]
    assert (await auth.post(f"{URL}/{mixed['id']}/confirm")).status_code == 409


async def test_large_batches_duplicate_at_boundary_and_redelivery(auth: httpx.AsyncClient) -> None:
    records = "".join(f"Demo {i},demo{i}@example.com\n" for i in range(201))
    preview = await _preview(
        auth, "large.csv", data=("Name,Email\n" + records + "Again,demo1@example.com\n").encode()
    )
    job = await _validate(auth, preview)
    assert job["status"] == "validating" and job["processed"] == 0
    ready = await _run(auth, job["id"])
    assert ready["valid"] == 201 and ready["duplicates"] == 1
    done = await _confirm(auth, ready)
    assert done["processed"] == 202 and done["created"] == 201
    async with Session() as db:
        raw = await db.scalar(select(ImportRow.raw).where(ImportRow.job_id == UUID(job["id"])))
        assert raw == []


async def test_concurrent_confirmation_claims_the_file_once(auth: httpx.AsyncClient) -> None:
    first = await _validate(auth, await _preview(auth, "customers.csv"))
    second = await _validate(auth, await _preview(auth, "customers.csv"))
    assert first["valid"] == 5 and second["valid"] == 5
    receipts = await asyncio.gather(
        *[auth.post(f"{URL}/{job['id']}/confirm") for job in (first, second)]
    )
    assert sorted(result.status_code for result in receipts) == [202, 409]
    successful = next(response.json() for response in receipts if response.status_code == 202)
    result = await _run(auth, successful["id"])
    assert result["created"] == 5


async def test_warehouse_and_order_imports_obey_catalog_prices(auth: httpx.AsyncClient) -> None:
    product = await _preview(auth, "multiple_sheets.xlsx", "equipment", sheet="Склад")
    stored = await _confirm(auth, await _validate(auth, product))
    assert stored["created"] == 1
    for sku, daily, weekly in [("GEN-001", "2500", "14000"), ("GEN-002", "3100", "17500")]:
        result = await auth.post(
            "/api/v1/equipment",
            json={
                "name": "Демо",
                "category": "Генераторы",
                "sku": sku,
                "quantity": 10,
                "daily_rate": daily,
                "weekly_rate": weekly,
            },
        )
        assert result.status_code == 201, result.text
    for source in ("orders_december.xlsx", "orders.csv"):
        plan = await _validate(auth, await _preview(auth, source, "orders"))
        assert plan["valid"] == 2, plan
        receipt = await _confirm(auth, plan)
        assert receipt["created"] == 2, receipt
    org = UUID(auth.headers["X-Org-ID"])
    async with Session() as db:
        record = await db.scalar(
            select(Order).where(Order.org_id == org, Order.external_id == "EX-102")
        )
        assert record and record.total == 17500 and record.status == "clarification"
        assert await db.scalar(select(func.count(Customer.id)).where(Customer.org_id == org)) == 4
        assert await db.scalar(select(func.count(Equipment.id)).where(Equipment.org_id == org)) == 3
    bad = await _preview(
        auth,
        "prices.csv",
        "orders",
        data=(
            b"Name,Email,SKU,Qty,Start,End,Amount\n"
            b"Draft,draft@example.com,GEN-002,2,2028-03-01,2028-03-03,1\n"
            b"Draft,draft@example.com,UNKNOWN,2,2028-03-01,2028-03-03,1"
        ),
    )
    summary = await _validate(auth, bad)
    assert {e["field"] for e in summary["errors"]} == {"amount", "sku"}


async def test_invalid_upload_and_lost_rights(auth: httpx.AsyncClient) -> None:
    response = await auth.post(URL + "/preview", files={"file": ("file.xlsx", b"broken-data")})
    assert response.status_code == 422 and response.json()["error"]["code"] == "invalid_spreadsheet"
    other = await _preview(auth, "customers.xlsx")
    invalid = await auth.post(
        f"{URL}/preview/{other['id']}/validate",
        json={"mapping": {"ФИО": "name", "Email": "owner"}, "mode": "create"},
    )
    assert invalid.status_code == 422


async def test_terminal_failure_no_secrets_and_employee_denied(
    db: AsyncSession, owner: Actor
) -> None:
    employee = replace(owner, role="employee")
    with pytest.raises(DomainError) as err:
        await service.preview(db, employee, "a.csv", b"Name,Phone\nA,70000000001", "customers")
    assert err.value.status == 403
    draft = await service.preview(db, owner, "a.csv", b"Name,Phone\nA,70000000001", "customers")
    await service.validate(
        db, owner, draft.id, ValidationInput(mode="create", mapping=draft.mapping)
    )
    job = await service.confirm(db, owner, draft.id)
    data = {"job_id": str(job.id), "step": "apply", "revision": job.revision, "offset": 0}
    await service.on_failure(db, owner.org_id, data, "private failure detail")
    assert job.status == "failed" and job.message and "private" not in job.message
