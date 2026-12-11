import base64
import binascii
import csv
import math
import re
from collections.abc import Generator, Iterable
from io import BytesIO, StringIO
from typing import Annotated, Any, Literal
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import Field, StringConstraints, model_validator
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from forge.errors import WorkflowError
from forge.workflows.ocr import scan_pages
from forge.workflows.text import Label, Strict

# Possessive quantifiers keep matching linear on untrusted text with long whitespace runs.
CURRENCY = r"(?:TL|(?!(?:VAT|TAX|GST|KDV|NET|DUE)\b)[A-Z]{3})"
INVOICE_PATTERNS = {
    "invoice_number": re.compile(
        r"^(?:invoice|fatura)\s*+(?:number|numarası|no\.?|#)\s*+[:#-]?\s*+([\w/-]+)",
        re.IGNORECASE | re.MULTILINE,
    ),
    "invoice_date": re.compile(
        r"^(?:(?:invoice\s++)?date|(?:fatura\s++)?tarih[i]?)\s*+[:#-]\s*+([^\n]+)",
        re.IGNORECASE | re.MULTILINE,
    ),
    "total": re.compile(
        r"^(?:(?:grand\s++)?total(?:\s++due)?|(?:genel\s++)?toplam)"
        r"(?:[^\S\n]++:?|:)\s*+"
        rf"((?:{CURRENCY}[^\S\n]*+)?[$€£₺]?[^\S\n]*+[\d,.]*\d(?:[^\S\n]*+(?-i:{CURRENCY})\b)?)",
        re.IGNORECASE | re.MULTILINE,
    ),
    "vendor": re.compile(
        r"^(?:vendor|supplier|satıcı|tedarikçi)\s*+:\s*+([^\n]+)", re.IGNORECASE | re.MULTILINE
    ),
}

Encoded = Annotated[str, StringConstraints(min_length=4, max_length=2_800_000)]


class InvoiceInput(Strict):
    pdf_base64: Encoded


class InvoiceConfig(Strict):
    max_pages: int = Field(default=8, ge=1, le=20)
    ocr: bool = True
    ocr_language: Literal["eng", "tur", "eng+tur"] = "eng"
    max_ocr_pages: int = Field(default=4, ge=1, le=4)


class ReportInput(Strict):
    format: Literal["csv", "xlsx"]
    csv_text: str | None = Field(default=None, min_length=1, max_length=1_000_000)
    xlsx_base64: Encoded | None = None

    @model_validator(mode="after")
    def check_source(self) -> "ReportInput":
        if (self.format == "csv") != (self.csv_text is not None) or (self.format == "xlsx") != (
            self.xlsx_base64 is not None
        ):
            raise ValueError("Supply the content field matching the selected format.")
        return self


class ReportConfig(Strict):
    numeric_columns: list[Label] = Field(default_factory=list, max_length=30)
    sheet: Label | None = None
    delimiter: Literal[",", ";", "\t", "|"] = ","
    max_rows: int = Field(default=5000, ge=1, le=10000)


def decode(value: str) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise WorkflowError("file_encoding", "The file must be valid base64.") from exc


def invoice(data: InvoiceInput, config: InvoiceConfig) -> tuple[dict[str, Any], str]:
    try:
        payload = decode(data.pdf_base64)
        pdf = PdfReader(BytesIO(payload))
        if pdf.is_encrypted or len(pdf.pages) > config.max_pages:
            raise WorkflowError("pdf_limits", "The PDF is encrypted or exceeds the page limit.")
        page_texts = [page.extract_text()[:8000] for page in pdf.pages]
    except (PyPdfError, ValueError, OSError, RecursionError, OverflowError) as exc:
        raise WorkflowError("pdf_invalid", "The PDF could not be read.") from exc
    if config.ocr:
        scanned = [number for number, page in enumerate(page_texts, start=1) if not page.strip()]
        if len(scanned) > config.max_ocr_pages:
            raise WorkflowError("ocr_page_limit", "The PDF exceeds the configured OCR page limit.")
        if scanned:
            for number, page in zip(
                scanned, scan_pages(payload, scanned, config.ocr_language), strict=True
            ):
                page_texts[number - 1] = page
    extracted = "\n".join(page_texts)[:30_000]
    if not extracted.strip():
        raise WorkflowError("pdf_no_text", "The PDF has no readable text.")
    return invoice_fields(extracted), extracted


def invoice_fields(extracted: str) -> dict[str, Any]:
    matches = {key: pattern.search(extracted) for key, pattern in INVOICE_PATTERNS.items()}
    return {key: match[1].strip()[:120] if match else None for key, match in matches.items()}


def aggregate(rows: Iterable[Iterable[Any]], config: ReportConfig) -> dict[str, Any]:
    iterator = iter(rows)
    headers = [str(cell).strip() if cell is not None else "" for cell in next(iterator, ())]
    if not headers or not all(headers) or len(headers) > 100 or len(set(headers)) != len(headers):
        raise WorkflowError("report_header", "Use 1–100 unique, non-empty column headers.")
    if any(column not in headers for column in config.numeric_columns):
        raise WorkflowError("report_column", "A requested numeric column is missing.")
    positions = {column: headers.index(column) for column in config.numeric_columns}
    metrics = {column: {"count": 0, "sum": 0.0, "min": None, "max": None} for column in positions}
    row_count = 0
    for row in iterator:
        values = list(row)
        if not values:
            continue
        row_count += 1
        if row_count > config.max_rows or len(values) != len(headers):
            raise WorkflowError(
                "report_rows", "Rows exceed the configured limit or have inconsistent widths."
            )
        for column, index in positions.items():
            value = values[index]
            if value is None or value == "":
                continue
            try:
                number = float(value)
            except (ValueError, TypeError) as exc:
                raise WorkflowError(
                    "report_numeric", "A numeric column contains a non-numeric value."
                ) from exc
            entry = metrics[column]
            total = float(entry["sum"] or 0) + number
            if not math.isfinite(number) or not math.isfinite(total):
                raise WorkflowError("report_numeric", "A numeric value or sum is out of range.")
            entry["sum"] = total
            entry["count"] = int(entry["count"] or 0) + 1
            low, high = entry["min"], entry["max"]
            entry["min"] = number if low is None else min(low, number)
            entry["max"] = number if high is None else max(high, number)
    return {"row_count": row_count, "columns": headers, "numeric": metrics}


def excel_rows(payload: bytes, sheet: str | None) -> Generator[Iterable[Any], None, None]:
    with ZipFile(BytesIO(payload)) as archive:
        entries = archive.infolist()
        if len(entries) > 200 or sum(entry.file_size for entry in entries) > 15_000_000:
            raise WorkflowError(
                "xlsx_limits", "The expanded workbook exceeds the supported limits."
            )
    workbook = load_workbook(BytesIO(payload), read_only=True, data_only=True, keep_links=False)
    try:
        if sheet and sheet not in workbook.sheetnames:
            raise WorkflowError("xlsx_sheet", "The selected sheet does not exist.")
        worksheet = workbook[sheet] if sheet else workbook.worksheets[0]
        # Exporters often declare a wrong range, which would silently drop rows and columns.
        worksheet.reset_dimensions()
        width = 0
        for cells in worksheet.iter_rows(values_only=True):
            row = list(cells)
            while row and row[-1] is None:
                row.pop()
            if row:
                width = width or len(row)
                yield row + [None] * (width - len(row))
    finally:
        workbook.close()


def report(data: ReportInput, config: ReportConfig) -> dict[str, Any]:
    try:
        if data.csv_text is not None:
            return aggregate(
                csv.reader(
                    StringIO(data.csv_text.lstrip("\ufeff")),
                    delimiter=config.delimiter,
                    strict=True,
                ),
                config,
            )
        rows = excel_rows(decode(data.xlsx_base64 or ""), config.sheet)
        try:
            return aggregate(rows, config)
        finally:
            rows.close()
    except (
        BadZipFile,
        InvalidFileException,
        ParseError,
        ValueError,
        KeyError,
        OSError,
        csv.Error,
    ) as exc:
        raise WorkflowError("report_invalid", "The spreadsheet could not be read.") from exc
