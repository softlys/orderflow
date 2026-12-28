"""An issue workbook contains source values as literal strings, never executable formulas."""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .schemas import Problem


def issue_workbook(issues: list[Problem]) -> bytes:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "DataBridge"
    sheet.freeze_panes = "B2"
    sheet.sheet_view.showGridLines = False
    sheet.append(["Строка", "Поле", "Исходное значение", "Ошибка", "Что исправить"])
    for column, width in enumerate((12, 22, 38, 52, 65), 1):
        field = sheet.cell(1, column)
        field.fill = PatternFill("solid", fgColor="243C71")
        field.font = Font(name="Calibri", bold=True, color="FFFFFF")
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.row_dimensions[1].height = 25
    for index, issue in enumerate(issues, 2):
        sheet.cell(index, 1, issue.row)
        for column, value in enumerate(
            [issue.field, issue.value, issue.message, issue.suggestion], 2
        ):
            cell = sheet.cell(index, column, value)
            cell.data_type = "s"
            cell.number_format = "@"
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if index % 2 == 0:
                cell.fill = PatternFill("solid", fgColor="EFF4FC")
        sheet.row_dimensions[index].height = 32
    sheet.auto_filter.ref = f"A1:E{len(issues) + 1}"
    sheet.append([None, "Всего ошибок", len(issues)])
    sheet.cell(len(issues) + 2, 2).font = Font(bold=True)
    buffer = BytesIO()
    book.save(buffer)
    book.close()
    return buffer.getvalue()
