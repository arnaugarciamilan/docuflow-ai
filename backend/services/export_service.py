"""Exportación de documentos a CSV y Excel."""

import csv
import io
from collections.abc import Callable, Iterable
from datetime import date
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from models import Document

STATUS_LABELS = {
    "processing": "Procesando",
    "needs_review": "Pendiente de revisión",
    "auto_approved": "Aprobado automáticamente",
    "verified": "Verificado",
    "failed": "Error",
}

COLUMNS: list[tuple[str, Callable[[Document], Any]]] = [
    ("Título", lambda d: d.title),
    ("Tipo", lambda d: d.document_type),
    ("Entidad", lambda d: d.entity_name),
    ("Nº factura", lambda d: (d.extra_metadata or {}).get("invoice_number")),
    ("Fecha", lambda d: d.document_date),
    ("Subtotal", lambda d: d.subtotal),
    ("Impuestos", lambda d: d.tax_amount),
    ("Total", lambda d: d.amount),
    ("Divisa", lambda d: d.currency),
    ("Categoría", lambda d: d.category),
    ("Estado", lambda d: STATUS_LABELS[d.status]),
    ("Confianza", lambda d: d.confidence_score),
    ("Anomalías", lambda d: "; ".join(d.anomalies or [])),
    ("Resumen", lambda d: d.summary),
    ("Archivo", lambda d: d.original_filename),
]

MONEY_COLUMNS = {"Subtotal", "Impuestos", "Total"}
MAX_COLUMN_WIDTH = 60
# Una celda que empieza así se ejecuta como fórmula al abrir el CSV en Excel.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def to_csv(documents: Iterable[Document]) -> bytes:
    """CSV para Excel en español: separador `;`, coma decimal y BOM UTF-8."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow([header for header, _ in COLUMNS])
    for document in documents:
        writer.writerow([_csv_value(getter(document)) for _, getter in COLUMNS])
    return buffer.getvalue().encode("utf-8-sig")


def _csv_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.2f}".replace(".", ",")
    if isinstance(value, date):
        return value.isoformat()
    text = str(value)
    return f"'{text}" if text.startswith(FORMULA_PREFIXES) else text


def to_xlsx(documents: Iterable[Document]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Documentos"
    sheet.append([header for header, _ in COLUMNS])
    widths = [len(header) + 4 for header, _ in COLUMNS]

    for row, document in enumerate(documents, start=2):
        for column, (header, getter) in enumerate(COLUMNS, start=1):
            value = getter(document)
            if value is None:
                continue
            cell = sheet.cell(row=row, column=column)
            if isinstance(value, (float, date)):
                cell.value = value
                if header in MONEY_COLUMNS:
                    cell.number_format = "#,##0.00"
                elif header == "Confianza":
                    cell.number_format = "0%"
                else:
                    cell.number_format = "dd/mm/yyyy"
                length = 12
            else:
                text = ILLEGAL_CHARACTERS_RE.sub("", str(value))
                cell.value = text
                # Fuerza texto: openpyxl convierte en fórmula lo que empieza por "=".
                cell.data_type = "s"
                length = len(text)
            widths[column - 1] = max(widths[column - 1], length + 2)

    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4F46E5")
        cell.alignment = Alignment(vertical="center")
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = min(width, MAX_COLUMN_WIDTH)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
