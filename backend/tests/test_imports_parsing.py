from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from openpyxl import Workbook, load_workbook

from app.core.errors import DomainError
from app.modules.imports.fields import map_headers
from app.modules.imports.normalize import (
    RowProblem,
    check_mapping,
    identities,
    mapped_values,
    normalize,
)
from app.modules.imports.report import issue_workbook
from app.modules.imports.schemas import Problem
from app.modules.imports.spreadsheet import FileProblem, parse_file

EXAMPLES = Path(__file__).parents[2] / "examples"


@pytest.mark.parametrize(
    ("filename", "entity", "total"),
    [
        ("customers.xlsx", "customers", 8),
        ("customers_errors.xlsx", "customers", 6),
        ("customers_duplicates.xlsx", "customers", 6),
        ("customers.csv", "customers", 5),
        ("unusual_headers.xlsx", "customers", 4),
        ("multiple_sheets.xlsx", "customers", 4),
        ("orders_december.xlsx", "orders", 2),
        ("orders.csv", "orders", 2),
        ("warehouse.xlsx", "equipment", 3),
    ],
)
def test_examples_have_real_records(filename: str, entity: str, total: int) -> None:
    sheet = parse_file(filename, (EXAMPLES / filename).read_bytes(), entity)
    assert len(sheet.rows) == total
    assert sheet.header_row == (3 if filename.endswith(".xlsx") else 1)
    check_mapping(entity, sheet.mapping, sheet.headers)
    if filename == "orders.csv":
        assert sheet.encoding == "windows-1251" and sheet.delimiter == ";"
        result = normalize(entity, mapped_values(sheet.headers, sheet.mapping, sheet.rows[0][1]))
        assert result["amount"] == "5000.00" and result["end_date"] == "2027-12-05"


def test_multisheet_and_nonstandard_headers_are_selectable() -> None:
    body = (EXAMPLES / "multiple_sheets.xlsx").read_bytes()
    sheet = parse_file("a.xlsx", body, "equipment", sheet="Склад", header_row=3)
    assert sheet.sheets == ["Клиенты", "Склад"] and sheet.rows[0][1][0] == "EXH-501"
    with pytest.raises(FileProblem):
        parse_file("a.xlsx", body, "equipment", sheet="not found")
    custom = "выгрузка\nКонтрагент|Моб.|Моб.\nАлиса|70000000001|70000000002".encode("utf-16")
    selected = parse_file("a.csv", custom, "customers", header_row=2)
    assert selected.encoding == "utf-16" and selected.headers[-1] == "Моб. (2)"
    assert map_headers(["Name", "Email", "Почта", "Тел."], "customers") == {
        "Name": "name",
        "Email": "email",
        "Тел.": "phone",
    }


def _archive(filename: str, content: bytes) -> bytes:
    buf = BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", b"<Types/>")
        archive.writestr("xl/workbook.xml", b"<workbook/>")
        archive.writestr(filename, content)
    return buf.getvalue()


@pytest.mark.parametrize(
    ("filename", "body"),
    [
        ("../bad.csv", b"a,b\n1,2"),
        ("work.xls", b"x"),
        ("file.csv", b""),
        ("file.csv", b"\x00binary;here"),
        ("file.csv", b"hello"),
        ("file.csv", b"a,b\n"),
        ("file.csv", b'a,b\n"incomplete,cell'),
        ("file.csv", b"a,b\nx," + b"z" * 2049),
        ("file.csv", b"a,b\n1," + b"v," * 65),
        ("bad.xlsx", b"not a workbook"),
        ("file.xlsx", _archive("xl/vbaProject.bin", b"blocked")),
        ("file.xlsx", _archive("../escape", b"blocked")),
        ("file.xlsx", _archive("sheet.xml", b"<!DOCTYPE sheet><sheet/>")),
        ("file.xlsx", _archive("sheet.xml", b"<sheet TargetMode='External'/>")),
        ("file.xlsx", _archive("sheet.xml", b"x" * 500_000)),
    ],
)
def test_rejects_malformed_or_unsafe_files(filename: str, body: bytes) -> None:
    with pytest.raises(FileProblem):
        parse_file(filename, body, "customers")


def test_excel_formulas_rejected_and_reports_render_input_as_text() -> None:
    book = Workbook()
    assert book.active
    book.active.append(["Name", "Email"])
    book.active.append(["=1+2", "demo@example.com"])
    output = BytesIO()
    book.save(output)
    with pytest.raises(FileProblem, match="формул"):
        parse_file("a.xlsx", output.getvalue(), "customers")
    exported = issue_workbook(
        [Problem(row=2, field="name", value="=1+2", message="Ошибка", suggestion="Проверить")]
    )
    report = load_workbook(BytesIO(exported), data_only=False)
    assert report.active and report.active["C2"].value == "=1+2"
    assert report.active["C2"].data_type == "s" and report.active.freeze_panes == "B2"
    assert report.active.auto_filter.ref == "A1:E2"


def test_normalization_and_identifiers_distinguish_intentional_duplicates() -> None:
    customer = normalize(
        "customers",
        {
            "name": "  Демо  ",
            "phone": "8 (000) 000-01-02",
            "email": "Record@EXAMPLE.COM",
            "tags": "vip,зарезервировано;vip",
        },
    )
    assert customer == {
        "name": "Демо",
        "phone": "+70000000102",
        "email": "record@example.com",
        "tags": ["vip", "зарезервировано"],
    }
    raw = {
        "sku": "demo-1",
        "quantity": "2.0",
        "phone": "+70000000102",
        "start_date": "46000",
        "end_date": "46003",
        "amount": "1 000,50 ₽",
    }
    order = normalize("orders", raw)
    assert order["amount"] == "1000.50" and order["quantity"] == 2
    assert identities("orders", order) == identities("orders", {**order})
    assert identities("orders", {**order, "external_id": "a"}) != identities(
        "orders", {**order, "external_id": "b"}
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "=1+2"},
        {"name": "＠TEST"},
        {"name": "+1"},
        {"name": ""},
        {"email": "wrong"},
        {"status": "unknown"},
        {"phone": "oops"},
    ],
)
def test_untrusted_or_invalid_cell(bad: dict[str, str]) -> None:
    with pytest.raises(RowProblem):
        normalize("customers", {"name": "demo", "email": "demo@example.com"} | bad)


@pytest.mark.parametrize(
    "bad",
    [
        {"amount": "-1"},
        {"amount": "1,234.50"},
        {"amount": "1.321"},
        {"quantity": "0"},
        {"quantity": "1.2"},
        {"end_date": "15.10.2026"},
        {"start_date": "31.02.2026"},
    ],
)
def test_order_validation_rejects_ambiguous_prices_and_dates(bad: dict[str, str]) -> None:
    row = {
        "sku": "N",
        "quantity": "2",
        "phone": "70000000001",
        "start_date": "2026-10-15",
        "end_date": "2026-10-20",
    }
    with pytest.raises(RowProblem):
        normalize("orders", row | bad)


@pytest.mark.parametrize(
    "mapping",
    [
        {"A": "name"},
        {"A": "phone"},
        {"A": "name", "B": "name"},
        {"A": "name", "B": "owner"},
        {"A": "name", "C": "email"},
    ],
)
def test_invalid_mapping_is_never_submitted(mapping: dict[str, str]) -> None:
    with pytest.raises(DomainError):
        check_mapping("customers", mapping, ["A", "B"])
