import asyncio
import csv
from datetime import datetime
from decimal import Decimal
from io import BytesIO, StringIO
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Response
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from app.api.deps import DB, Current
from app.core.errors import DomainError
from app.core.schemas import Data, Filters
from app.modules.analytics.service import report
from app.modules.customers.service import list_customers
from app.modules.inventory.service import list_equipment
from app.modules.orders.views import list_orders
from app.modules.tasks.service import list_tasks

router = APIRouter(tags=["Reports"])
COLUMNS = {
    "orders": "number customer_name status start_date end_date total paid deposit_held currency source",
    "customers": "name last_name company phone email status orders_count total",
    "equipment": "sku name category quantity available daily_rate weekly_rate deposit",
    "tasks": "title order_number assignee_name status deadline priority rework",
    "analytics": "date orders revenue",
}
TITLES = dict(
    number="Заказ",
    customer_name="Клиент",
    status="Статус",
    start_date="Выдача",
    end_date="Возврат",
    total="Сумма",
    paid="Оплачено",
    deposit_held="Залог",
    currency="Валюта",
    source="Канал",
    name="Название / имя",
    last_name="Фамилия",
    company="Компания",
    phone="Телефон",
    email="Email",
    orders_count="Заказы",
    sku="SKU",
    category="Категория",
    quantity="Количество",
    available="Доступно",
    daily_rate="Сутки",
    weekly_rate="Неделя",
    deposit="Залог",
    title="Задача",
    order_number="Заказ",
    assignee_name="Исполнитель",
    deadline="Срок",
    priority="Приоритет",
    rework="Доработки",
    date="Дата",
    orders="Заказы",
    revenue="Выручка",
)


def render(entity: str, records: list[Data], fmt: str, zone: str) -> bytes:
    columns = COLUMNS[entity].split()
    rows: list[list] = [[TITLES[k] for k in columns]]
    for record in records:
        values = []
        for key in columns:
            value = record.get(key)
            if isinstance(value, datetime):
                value = value.astimezone(ZoneInfo(zone)).replace(tzinfo=None)
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                value = "'" + value
            values.append(value)
        rows.append(values)
    if fmt == "csv":
        out = StringIO()
        csv.writer(out, delimiter=";").writerows(rows)
        return out.getvalue().encode("utf-8-sig")
    book = Workbook()
    sheet = book.active
    assert sheet
    sheet.title = entity.title()
    for r in rows:
        sheet.append(r)
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False
    sheet.row_dimensions[1].height = 26
    for i, k in enumerate(columns, 1):
        header = sheet.cell(1, i)
        header.fill = PatternFill("solid", fgColor="32417A")
        header.font = Font(color="FFFFFF", bold=True)
        sheet.column_dimensions[get_column_letter(i)].width = min(
            50, max(17, max(len(str(r[i - 1])) for r in rows) + 4)
        )
        for j, r in enumerate(rows[1:], 2):
            if isinstance(r[i - 1], Decimal):
                sheet.cell(j, i).number_format = "#,##0.00"
        if k in {
            "total",
            "paid",
            "deposit_held",
            "orders",
            "revenue",
            "quantity",
            "available",
            "orders_count",
            "rework",
        }:
            cell = sheet.cell(len(rows) + 1, i, sum((r[i - 1] for r in rows[1:]), 0))
            cell.font = Font(bold=True)
    sheet.cell(len(rows) + 1, 1, "Итого")
    stream = BytesIO()
    book.save(stream)
    return stream.getvalue()


@router.get("/exports/{entity}")
async def export(
    db: DB,
    actor: Current,
    entity: Literal["customers", "orders", "tasks", "equipment", "analytics"],
    f: Annotated[Filters, Query()],
    format: Literal["csv", "xlsx"] = "xlsx",
) -> Response:
    actor.require("analytics")
    records: list[Data] = []
    if entity == "analytics":
        records = (await report(db, actor, f))["series"]
    else:
        fetch = {
            "orders": list_orders,
            "customers": list_customers,
            "tasks": list_tasks,
            "equipment": list_equipment,
        }[entity]
        for n in range(1, 101):
            result = await fetch(db, actor, f.model_copy(update={"page": n, "size": 100}))
            if result["total"] > 10000:
                raise DomainError(
                    "report_limit", "Уточните фильтры для выгрузки до 10 000 строк", 422
                )
            records.extend(result["items"])
            if len(records) >= result["total"]:
                break
    body = await asyncio.to_thread(render, entity, records, format, actor.org.timezone)
    mime = (
        "text/csv"
        if format == "csv"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return Response(
        body,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{entity}.{format}"'},
    )
