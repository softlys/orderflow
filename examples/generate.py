"""Regenerate the synthetic DataBridge fixtures with the backend Python environment."""

import csv
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

ROOT = Path(__file__).parent
CUSTOMERS = ["ФИО", "Телефон", "Email", "Компания", "Адрес", "Теги", "Статус"]
EQUIPMENT = [
    "Артикул",
    "Название",
    "Категория",
    "Количество",
    "Цена за сутки",
    "Цена за неделю",
    "Залог",
    "Склад",
]


def clients(first: int, count: int) -> list[list[str]]:
    names = (
        "Мира Ветрова",
        "Север Лунёв",
        "Софья Листова",
        "Роман Озёрный",
        "Алиса Полевая",
        "Олег Долин",
        "Вера Берёзова",
        "Лев Речной",
    )
    labels = ("Форма", "Свет", "Зенит", "Спектр")
    return [
        [
            names[i % len(names)],
            f"+7 (000) 040-{i:02}-10",
            f"rentora-file-{i}@example.com",
            f"Демо {labels[i % 4]}",
            f"Примерск, Тестовая улица, {i}",
            "выставки, прокат",
            "VIP" if i % 4 == 0 else "Активный",
        ]
        for i in range(first, first + count)
    ]


def sheet(book: Workbook, name: str, heading: list[str], rows: list[list[Any]]) -> None:
    ws: Worksheet = book.create_sheet(name)
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.sheet_properties.tabColor = "455BDD"
    ws.append(["RENTORA   /   DATABRIDGE"])
    ws.append(["Учебный набор • Все контакты и операции вымышлены"])
    ws.append(heading)
    for index in (1, 2):
        ws.merge_cells(start_row=index, start_column=1, end_row=index, end_column=len(heading))
        cell = ws.cell(index, 1)
        cell.font = Font(
            name="Calibri",
            bold=index == 1,
            color="FFFFFF" if index == 1 else "37426B",
            size=14 if index == 1 else 11,
        )
        cell.fill = PatternFill("solid", fgColor="24335B" if index == 1 else "EEF2FC")
        cell.alignment = Alignment(vertical="center", indent=1)
        ws.row_dimensions[index].height = 30 if index == 1 else 24
    for col, header in enumerate(heading, 1):
        field = ws.cell(3, col)
        field.fill = PatternFill("solid", fgColor="3E53B8")
        field.font = Font(bold=True, color="FFFFFF")
        field.alignment = Alignment(vertical="center", indent=1)
        width = max(len(header), *(len(str(r[col - 1] or "")) for r in rows))
        ws.column_dimensions[get_column_letter(col)].width = min(45, max(16, width + 6))
    ws.row_dimensions[3].height = 24
    for index, row in enumerate(rows, 4):
        ws.append(row)
        ws.row_dimensions[index].height = 23
        for col, value in enumerate(row, 1):
            cell = ws.cell(index, col)
            cell.alignment = Alignment(
                vertical="center",
                indent=1,
                horizontal="right" if isinstance(value, int) else "left",
            )
            cell.font = Font(color="23345A")
            if index % 2:
                cell.fill = PatternFill("solid", fgColor="F2F5FB")
            if isinstance(value, date):
                cell.number_format = "dd.mm.yyyy"
            if heading[col - 1] in {"Сумма", "Цена за сутки", "Цена за неделю", "Залог"}:
                cell.number_format = '#,##0.00 "₽"'
    ws.freeze_panes = "B4"
    ws.auto_filter.ref = f"A3:{get_column_letter(len(heading))}{len(rows) + 3}"


def save(name: str, *sheets: tuple[str, list[str], list[list[Any]]]) -> None:
    book = Workbook()
    if book.active is not None:
        book.remove(book.active)
    book.properties.creator = "OrderFlow"
    book.properties.title = "Rentora • DataBridge"
    book.properties.created = datetime(2026, 12, 1, tzinfo=UTC)
    for tab in sheets:
        sheet(book, *tab)
    book.save(ROOT / name)
    book.close()


def main() -> None:
    save("customers.xlsx", ("Клиенты", CUSTOMERS, clients(10, 8)))
    errors = clients(20, 6)
    errors[1][1] = "нет номера"
    errors[2][2] = "адрес без домена"
    errors[3][0] = ""
    errors[4][6] = "ожидает решения"
    save("customers_errors.xlsx", ("Проверка", CUSTOMERS, errors))
    duplicates = clients(30, 4)
    duplicates.extend([duplicates[0], duplicates[2]])
    save("customers_duplicates.xlsx", ("Повторы", CUSTOMERS, duplicates))
    save(
        "unusual_headers.xlsx",
        (
            "Выгрузка",
            ["Client Name", "Mobile", "Почта", "Company name", "Куда привезти", "Labels", "State"],
            clients(40, 4),
        ),
    )
    goods = [
        ["EXH-401", "Прожектор выставочный", "Освещение", 12, 800, 4500, 3000, "Демо • Восток"],
        ["EXH-402", "Колонка активная", "Мероприятия", 8, 1500, 8800, 7000, "Демо • Запад"],
        ["EXH-403", "Стенд модульный", "Мероприятия", 5, 2300, 12500, 9500, "Демо • Запад"],
    ]
    save("warehouse.xlsx", ("Остатки", EQUIPMENT, goods))
    save(
        "multiple_sheets.xlsx",
        ("Клиенты", CUSTOMERS, clients(50, 4)),
        (
            "Склад",
            EQUIPMENT,
            [
                ["EXH-501", "Прожектор фасадный", "Освещение", 9, 900, 5400, 4000, "Демо • Север"],
            ],
        ),
    )
    orders = [
        [
            "EX-101",
            "Марта Громова",
            "rentora-file-61@example.com",
            "GEN-001",
            2,
            date(2027, 12, 4),
            date(2027, 12, 7),
            15000,
            "Новый",
        ],
        [
            "EX-102",
            "Лука Озеров",
            "rentora-file-62@example.com",
            "GEN-002",
            1,
            date(2027, 12, 6),
            date(2027, 12, 13),
            17500,
            "Уточнение",
        ],
    ]
    save(
        "orders_december.xlsx",
        (
            "Декабрь",
            [
                "Номер заказа",
                "Клиент",
                "Email",
                "SKU",
                "Кол-во",
                "Дата выдачи",
                "Дата возврата",
                "Сумма",
                "Статус",
            ],
            orders,
        ),
    )
    with (ROOT / "customers.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(CUSTOMERS)
        records = clients(70, 5)
        records[0][1] = "8 000 040 70 10"
        records[1][1] = "70000407110"
        records[2][1] = ""
        records[3][2] = "  RENTORA-file-73@EXAMPLE.COM  "
        writer.writerows(records)
    with (ROOT / "orders.csv").open("w", encoding="cp1251", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(
            ["Order ID", "Client Name", "Email", "SKU", "Qty", "Order Date", "Return Date", "Total"]
        )
        writer.writerows(
            [
                [
                    "EX-201",
                    "Иван Зимний",
                    "rentora-file-81@example.com",
                    "GEN-001",
                    1,
                    "03.12.2027",
                    "05/12/2027",
                    "5 000,00",
                ],
                [
                    "EX-202",
                    "Лада Светлова",
                    "rentora-file-82@example.com",
                    "GEN-002",
                    2,
                    "2027-12-10",
                    "2027-12-11",
                    "6200.00",
                ],
            ]
        )


if __name__ == "__main__":
    main()
