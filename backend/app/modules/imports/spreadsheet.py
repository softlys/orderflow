"""Bounded input parser for CSV and macro-free OOXML workbooks."""

import csv
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime
from io import BytesIO, StringIO
from pathlib import PurePosixPath
from xml.parsers.expat import ExpatError, ParserCreate
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .fields import canonical, map_headers, vocabulary

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 10_000
MAX_COLUMNS = 64
MAX_CELL = 2048
MAX_HEADERS = 30
MAX_VALUES = 250_000
MAX_TEXT = 8 * 1024 * 1024
MAX_INFLATED = 32 * 1024 * 1024
MAX_SHEETS = 20
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ufffe\uffff]")
UNSAFE_ARCHIVE = "Книга содержит небезопасные вложения или превышает лимиты распаковки."


class FileProblem(ValueError):
    """A safe, user-facing explanation of why the file cannot be imported."""


@dataclass(frozen=True)
class Sheet:
    sheets: list[str]
    sheet: str
    header_row: int
    headers: list[str]
    rows: list[tuple[int, list[str]]]
    mapping: dict[str, str]
    encoding: str | None = None
    delimiter: str | None = None


def _check_xml(content: bytes, filename: str) -> None:
    """Bound the XML structure before openpyxl builds styles and shared strings."""
    parser = ParserCreate()
    depth = 0
    count = 0
    limit = 1_200_000 if filename.startswith("xl/worksheets/") else 550_000
    if filename.endswith("styles.xml"):
        limit = 35_000

    def start(name: str, attributes: dict[str, str]) -> None:
        nonlocal depth, count
        depth += 1
        count += 1
        if depth > 64 or count > limit or len(attributes) > 100:
            raise FileProblem(UNSAFE_ARCHIVE)
        if attributes.get("TargetMode", "").casefold() == "external":
            raise FileProblem("Удалите внешние ссылки из книги перед загрузкой.")

    def end(name: str) -> None:
        nonlocal depth
        depth -= 1

    def forbidden(*args: object) -> None:
        raise FileProblem(UNSAFE_ARCHIVE)

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.StartDoctypeDeclHandler = forbidden
    parser.EntityDeclHandler = forbidden
    parser.Parse(content, True)


def _preflight(body: bytes) -> None:
    with ZipFile(BytesIO(body)) as archive:
        parts = archive.infolist()
        if len(parts) > 500 or sum(p.file_size for p in parts) > MAX_INFLATED:
            raise FileProblem(UNSAFE_ARCHIVE)
        seen: set[str] = set()
        for part in parts:
            path = part.filename.casefold()
            if (
                path in seen
                or path.startswith("/")
                or ".." in PurePosixPath(path).parts
                or "\\" in path
                or ":" in path
                or part.flag_bits & 1
                or part.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                or part.file_size > 250 * max(1, part.compress_size)
                or path.startswith(("xl/externallinks/", "xl/embeddings/", "xl/activex/"))
                or path.endswith((".bin", ".exe", ".vba", ".js", ".xlsm"))
            ):
                raise FileProblem(UNSAFE_ARCHIVE)
            seen.add(path)
            if path.endswith((".xml", ".rels")):
                data = archive.read(part)
                if path == "[content_types].xml" and b"macroenabled" in data.lower():
                    raise FileProblem(UNSAFE_ARCHIVE)
                _check_xml(data, path)
        if not {"xl/workbook.xml", "[content_types].xml"}.issubset(seen):
            raise FileProblem("Ожидается книга Excel в формате XLSX.")


def _text(cell: object) -> str:
    if cell is None:
        return ""
    if isinstance(cell, datetime) and cell.time() == datetime.min.time():
        return cell.date().isoformat()
    if isinstance(cell, date):
        return cell.isoformat()
    value = str(cell).strip()
    if len(value) > MAX_CELL or CONTROL.search(value):
        raise FileProblem("В ячейке более 2048 символов или недопустимые управляющие знаки.")
    return value


def _read_rows(values: Iterable[Iterable[object]]) -> list[tuple[int, list[str]]]:
    rows: list[tuple[int, list[str]]] = []
    cells = chars = 0
    for number, line in enumerate(values, 1):
        if number > MAX_ROWS + MAX_HEADERS:
            raise FileProblem("Разделите файл на части по 10 000 строк.")
        row = [_text(c) for c in line]
        while row and not row[-1]:
            row.pop()
        if not row:
            continue
        if len(row) > MAX_COLUMNS:
            raise FileProblem("Поддерживается не более 64 столбцов.")
        cells += len(row)
        chars += sum(map(len, row))
        if cells > MAX_VALUES or chars > MAX_TEXT:
            raise FileProblem("Слишком много данных. Разделите таблицу на несколько файлов.")
        rows.append((number, row))
    return rows


def _excel(body: bytes, sheet: str | None) -> tuple[list[str], str, list[tuple[int, list[str]]]]:
    _preflight(body)
    book = load_workbook(BytesIO(body), read_only=True, keep_links=False, data_only=False)
    try:
        sheets = [s.title for s in book.worksheets if s.sheet_state == "visible"]
        if not 1 <= len(sheets) <= MAX_SHEETS:
            raise FileProblem("В книге должно быть от 1 до 20 видимых листов.")
        selected = sheet or sheets[0]
        if selected not in sheets:
            raise FileProblem("Указанный лист не найден.")
        worksheet = book[selected]
        worksheet.reset_dimensions()

        def records() -> Iterator[list[object]]:
            for row in worksheet.iter_rows():
                if len(row) > MAX_COLUMNS:
                    raise FileProblem("Поддерживается не более 64 столбцов.")
                if any(cell.data_type == "f" for cell in row):
                    raise FileProblem("Перенесите результаты формул в таблицу как значения.")
                yield [cell.value for cell in row]

        return sheets, selected, _read_rows(records())
    finally:
        book.close()


def _decode(body: bytes) -> tuple[str, str]:
    if body.startswith((b"\xff\xfe", b"\xfe\xff")):
        return body.decode("utf-16"), "utf-16"
    try:
        return body.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        return body.decode("cp1251"), "windows-1251"


def _delimiter(data: str) -> str:
    sample = "\n".join(data[:65_536].splitlines()[:40])
    candidates: list[tuple[int, int, str]] = []
    for char in (",", ";", "\t", "|"):
        counts = Counter(len(r) for r in csv.reader(StringIO(sample), delimiter=char))
        counts.pop(0, None)
        counts.pop(1, None)
        width, matches = counts.most_common(1)[0] if counts else (0, 0)
        candidates.append((matches, width, char))
    matches, _, result = max(candidates)
    if not matches:
        raise FileProblem(
            "Не найден разделитель CSV. Используйте запятую, точку с запятой, табуляцию или |."
        )
    return result


def _headers(values: list[str]) -> list[str]:
    headers: list[str] = []
    for index, value in enumerate(values, 1):
        if len(value) > 120 or value.startswith(("=", "＝")):
            raise FileProblem("Сократите заголовки до 120 символов и удалите формулы.")
        name = value or f"Столбец {index}"
        unique = name
        counter = 2
        while unique in headers:
            unique = f"{name} ({counter})"
            counter += 1
        headers.append(unique)
    return headers


def parse_file(
    filename: str, body: bytes, entity: str, sheet: str | None = None, header_row: int | None = None
) -> Sheet:
    if not body or len(body) > MAX_BYTES:
        raise FileProblem("Загрузите непустой файл размером до 10 МБ.")
    if (
        not filename
        or len(filename) > 180
        or CONTROL.search(filename)
        or any(c in filename for c in ("/", "\\", ":"))
    ):
        raise FileProblem("Недопустимое имя файла.")
    if header_row is not None and not 1 <= header_row <= MAX_HEADERS:
        raise FileProblem("Укажите строку заголовков от 1 до 30.")
    encoding = delimiter = None
    try:
        if filename.casefold().endswith(".csv"):
            if sheet and sheet != "CSV":
                raise FileProblem("CSV содержит только один лист.")
            data, encoding = _decode(body)
            if CONTROL.search(data):
                raise FileProblem("Файл содержит бинарные данные или недопустимые символы.")
            delimiter = _delimiter(data)
            rows = _read_rows(
                csv.reader(StringIO(data, newline=""), delimiter=delimiter, strict=True)
            )
            sheets, selected = ["CSV"], "CSV"
        elif filename.casefold().endswith(".xlsx"):
            sheets, selected, rows = _excel(body, sheet)
        else:
            raise FileProblem("Поддерживаются только файлы CSV и XLSX.")
    except FileProblem:
        raise
    except (
        BadZipFile,
        ExpatError,
        DefusedXmlException,
        InvalidFileException,
        csv.Error,
        OSError,
        ValueError,
        IndexError,
        KeyError,
        TypeError,
        AttributeError,
        OverflowError,
        RuntimeError,
        EOFError,
        SyntaxError,
    ) as exc:
        raise FileProblem(
            "Не удалось прочитать файл. Сохраните заново в формате XLSX или CSV."
        ) from exc

    aliases = vocabulary(entity)
    candidates = [
        (idx, line)
        for idx, line in rows
        if idx <= MAX_HEADERS and (header_row is None or idx == header_row)
    ]
    if not candidates:
        raise FileProblem("Строка заголовков не найдена.")

    def score(row: tuple[int, list[str]]) -> tuple[int, int]:
        cells = row[1]
        return len({canonical(c) for c in cells} & aliases.keys()), sum(bool(c) for c in cells)

    number, values = max(candidates, key=score)
    headers = _headers(values)
    body_rows = [(i, line) for i, line in rows if i > number]
    if not body_rows:
        raise FileProblem("После строки заголовков нет данных.")
    if len(body_rows) > MAX_ROWS:
        raise FileProblem("Разделите таблицу на части по 10 000 строк.")
    return Sheet(
        sheets,
        selected,
        number,
        headers,
        body_rows,
        map_headers(headers, entity),
        encoding,
        delimiter,
    )
