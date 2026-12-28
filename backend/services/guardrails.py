"""Guardrails deterministas: comprueban con código lo que ha extraído la IA."""

import math
import uuid

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from config import get_settings
from models import Document, normalize_key

CRITICAL_FIELDS: dict[str, tuple[str, ...]] = {
    "factura": ("entity_name", "document_date", "amount"),
    "curriculum": ("entity_name",),
    "correo": ("entity_name",),
    "contrato": ("entity_name", "document_date"),
    "otro": (),
}

FIELD_LABELS = {
    "entity_name": "entidad",
    "document_date": "fecha",
    "amount": "importe total",
}


def run_guardrails(session: Session, document: Document) -> list[str]:
    """Devuelve las anomalías encontradas. Una lista vacía significa que todo es correcto."""
    checks = (
        check_invoice_math(document),
        check_duplicate(session, document),
        check_confidence(document),
        check_field_confidence(document),
        check_missing_fields(document),
    )
    return [anomaly for anomaly in checks if anomaly is not None]


def apply_guardrails(session: Session, document: Document) -> None:
    """Ejecuta los guardrails y guarda el resultado en el documento."""
    anomalies = run_guardrails(session, document)
    document.anomalies = anomalies
    document.needs_review = bool(anomalies)
    document.was_flagged = bool(document.was_flagged or anomalies)


def check_invoice_math(document: Document) -> str | None:
    """Base + impuestos - retención debe coincidir con el total."""
    if document.document_type != "factura":
        return None
    subtotal, tax, amount = document.subtotal, document.tax_amount, document.amount
    if subtotal is None or tax is None or amount is None:
        return None

    # Las facturas de profesionales en España restan el IRPF del total.
    withholding = _withholding(document)
    expected = subtotal + tax - withholding
    # Redondear evita que 0.05 falle por la representación binaria de los decimales.
    difference = round(abs(expected - amount), 2)
    if difference <= get_settings().math_tolerance:
        return None

    formula = f"{_number(subtotal)} + {_number(tax)}"
    if withholding:
        formula += f" - {_number(withholding)} de retención"
    return (
        f"Los importes no cuadran: {formula} = {_number(expected)}, "
        f"pero el total es {_number(amount)} (diferencia de {_number(difference)})"
    )


def _number(value: float) -> str:
    """Formato español: 1.234,56."""
    return f"{value:,.2f}".translate(str.maketrans(",.", ".,"))


def _withholding(document: Document) -> float:
    value = (document.extra_metadata or {}).get("withholding_amount")
    if value is None or isinstance(value, bool):
        return 0.0
    try:
        number = abs(float(value))
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def check_duplicate(session: Session, document: Document) -> str | None:
    """Busca el mismo archivo, o una factura con los mismos datos identificativos."""
    matches = []
    if document.content_hash:
        matches.append(Document.content_hash == document.content_hash)

    entity_key = normalize_key(document.entity_name)
    if document.document_type == "factura" and entity_key:
        same_entity = and_(
            Document.document_type == "factura", Document.entity_name_key == entity_key
        )
        invoice_key = normalize_key((document.extra_metadata or {}).get("invoice_number"))
        if invoice_key:
            matches.append(and_(same_entity, Document.invoice_number_key == invoice_key))
        if document.amount is not None and document.document_date is not None:
            matches.append(
                and_(
                    same_entity,
                    Document.amount == document.amount,
                    Document.document_date == document.document_date,
                )
            )
    if not matches:
        return None

    own_id: uuid.UUID = document.id
    original = session.scalars(
        select(Document)
        .where(Document.id != own_id, Document.pipeline_stage == "saved", or_(*matches))
        .order_by(Document.created_at)
        .limit(1)
    ).first()
    if original is None:
        return None
    name = original.title or original.original_filename or "sin título"
    return f"Posible documento duplicado: coincide con «{name}»"


def check_confidence(document: Document) -> str | None:
    threshold = get_settings().confidence_threshold
    score = document.confidence_score or 0.0
    if score >= threshold:
        return None
    return f"Confianza baja: {score * 100:.0f} % (mínimo {threshold * 100:.0f} %)"


def check_field_confidence(document: Document) -> str | None:
    """Una confianza global alta puede esconder un dato obligatorio dudoso."""
    threshold = get_settings().confidence_threshold
    scores = document.field_confidences or {}
    doubtful = [
        f"{FIELD_LABELS[name]} ({scores[name] * 100:.0f} %)"
        for name in CRITICAL_FIELDS.get(document.document_type or "otro", ())
        # Los que faltan ya los señala check_missing_fields.
        if getattr(document, name) is not None and scores.get(name, 1.0) < threshold
    ]
    if not doubtful:
        return None
    return f"Datos con confianza baja: {', '.join(doubtful)} (mínimo {threshold * 100:.0f} %)"


def check_missing_fields(document: Document) -> str | None:
    fields = CRITICAL_FIELDS.get(document.document_type or "otro", ())
    missing = [FIELD_LABELS[name] for name in fields if getattr(document, name) is None]
    return f"Faltan datos obligatorios: {', '.join(missing)}" if missing else None
