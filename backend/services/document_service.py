"""Consultas sobre documentos, compartidas por la API, la exportación y el agente."""

from typing import Any, Literal

from sqlalchemy import ColumnElement, Select, func, or_, select
from sqlalchemy.orm import Session

from config import get_settings
from models import Document, normalize_key
from schemas import (
    CategorySpend,
    CurrencyTotal,
    DashboardKPIs,
    DashboardResponse,
    DocumentFilters,
    TypeCount,
)

SortField = Literal["created_at", "document_date", "amount", "confidence_score"]
NO_CURRENCY = "Sin divisa"
NO_CATEGORY = "Sin categoría"

SEARCH_COLUMNS = (
    Document.title,
    Document.entity_name,
    Document.category,
    Document.summary,
    Document.original_filename,
)


def filter_conditions(filters: DocumentFilters) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    # Cada palabra debe aparecer en algún campo, sin importar el orden.
    for term in (filters.search or "").split():
        options = [column.icontains(term, autoescape=True) for column in SEARCH_COLUMNS]
        invoice_key = normalize_key(term)
        if invoice_key:
            options.append(Document.invoice_number_key.contains(invoice_key, autoescape=True))
        conditions.append(or_(*options))
    if filters.document_type:
        conditions.append(Document.document_type == filters.document_type)
    if filters.status:
        conditions.append(Document.status == filters.status)
    if filters.category:
        conditions.append(func.lower(Document.category) == filters.category.lower())
    if filters.date_from:
        conditions.append(Document.document_date >= filters.date_from)
    if filters.date_to:
        conditions.append(Document.document_date <= filters.date_to)
    if filters.min_amount is not None:
        conditions.append(Document.amount >= filters.min_amount)
    if filters.max_amount is not None:
        conditions.append(Document.amount <= filters.max_amount)
    return conditions


def documents_query(
    filters: DocumentFilters, sort: SortField = "created_at", descending: bool = True
) -> Select[tuple[Document]]:
    column = getattr(Document, sort)
    order = column.desc() if descending else column.asc()
    # El id desempata: sin él, la paginación podría repetir u omitir filas.
    return (
        select(Document)
        .where(*filter_conditions(filters))
        .order_by(order.nulls_last(), Document.id)
    )


def count_documents(session: Session, filters: DocumentFilters) -> int:
    query = select(func.count()).select_from(Document).where(*filter_conditions(filters))
    return session.scalar(query) or 0


def totals_by_currency(
    session: Session, conditions: list[ColumnElement[bool]]
) -> list[dict[str, Any]]:
    """Suma `amount` por divisa. Nunca mezcla monedas distintas."""
    rows = session.execute(
        select(Document.currency, func.sum(Document.amount), func.count())
        .where(Document.amount.is_not(None), *conditions)
        .group_by(Document.currency)
        .order_by(func.count().desc())
    )
    return [
        {"currency": currency or NO_CURRENCY, "total": round(float(total), 2), "count": count}
        for currency, total, count in rows
    ]


def spend_by_category(
    session: Session, conditions: list[ColumnElement[bool]]
) -> list[dict[str, Any]]:
    total = func.sum(Document.amount)
    rows = session.execute(
        select(Document.category, total, func.count())
        .where(Document.amount.is_not(None), *conditions)
        .group_by(Document.category)
        .order_by(total.desc())
    )
    return [
        {"category": category or NO_CATEGORY, "total": round(float(value), 2), "count": count}
        for category, value, count in rows
    ]


def build_dashboard(session: Session) -> DashboardResponse:
    saved = Document.pipeline_stage == "saved"
    invoices = [saved, Document.document_type == "factura"]

    def count(*conditions: ColumnElement[bool]) -> int:
        query = select(func.count()).select_from(Document).where(saved, *conditions)
        return session.scalar(query) or 0

    total = count()
    automated = count(Document.was_flagged.is_(False))
    totals = totals_by_currency(session, invoices)

    types = session.execute(
        select(Document.document_type, func.count())
        .where(saved, Document.document_type.is_not(None))
        .group_by(Document.document_type)
        .order_by(func.count().desc())
    )
    return DashboardResponse(
        kpis=DashboardKPIs(
            total_processed=total,
            pending_review=count(Document.status == "needs_review"),
            invoiced_volume_eur=next((t["total"] for t in totals if t["currency"] == "EUR"), 0.0),
            other_currencies=[
                CurrencyTotal(currency=t["currency"], total=t["total"])
                for t in totals
                if t["currency"] != "EUR"
            ],
            automation_rate=automated / total if total else None,
            # Solo cuenta lo que no necesitó a nadie: es una estimación prudente.
            estimated_minutes_saved=automated * get_settings().manual_minutes_per_document,
        ),
        spend_by_category=[
            CategorySpend(**row)
            for row in spend_by_category(session, [*invoices, Document.currency == "EUR"])
        ],
        documents_by_type=[TypeCount(document_type=kind, count=n) for kind, n in types],
    )
