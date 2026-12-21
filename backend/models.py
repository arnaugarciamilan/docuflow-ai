"""Modelos ORM: documentos, reglas de automatización y log de ejecuciones."""

import re
import unicodedata
import uuid
from datetime import UTC, date, datetime
from typing import Any, get_args

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Dialect,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    TypeDecorator,
    Uuid,
    case,
    event,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.ext.mutable import MutableDict, MutableList
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from schemas import ActionType, DocumentType, MatchMode, PipelineStage, SourceType

NORMALIZED_KEY_LENGTH = 255


def utcnow() -> datetime:
    return datetime.now(UTC)


def normalize_key(value: object) -> str | None:
    """Clave comparable: sin acentos, mayúsculas, espacios ni signos.

    "ACME, S.L." y "Acme SL" producen la misma clave, igual que "F-2026/001" y "f2026001".
    """
    if value is None:
        return None
    decomposed = unicodedata.normalize("NFKD", str(value).casefold())
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"[\W_]+", "", without_accents)[:NORMALIZED_KEY_LENGTH] or None


class UTCDateTime(TypeDecorator[datetime]):
    """Fecha y hora siempre en UTC. SQLite descarta la zona horaria; aquí se restaura."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Se requiere una fecha con zona horaria.")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def literal_enum(literal: Any, name: str) -> Enum:
    """Columna de texto con CHECK, generada a partir de un `Literal` de schemas.py."""
    return Enum(*get_args(literal), name=name, native_enum=False, create_constraint=True, length=32)


def json_type() -> Any:
    """JSONB en PostgreSQL y JSON en SQLite."""
    return JSON().with_variant(JSONB(), "postgresql")


class Money(TypeDecorator[float]):
    """Decimal exacto en la base de datos y siempre float en Python.

    SQLite devuelve int cuando el importe no tiene decimales.
    """

    impl = Numeric(14, 2, asdecimal=False)
    cache_ok = True

    def process_result_value(self, value: float | None, dialect: Dialect) -> float | None:
        return None if value is None else float(value)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)

    # Origen
    source_type: Mapped[SourceType] = mapped_column(literal_enum(SourceType, "source_type"))
    original_filename: Mapped[str | None] = mapped_column(Text)
    stored_filename: Mapped[str | None] = mapped_column(String(255), unique=True)
    mime_type: Mapped[str] = mapped_column(String(100))
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    content_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    raw_text: Mapped[str | None] = mapped_column(Text)

    # Pipeline
    pipeline_stage: Mapped[PipelineStage] = mapped_column(
        literal_enum(PipelineStage, "pipeline_stage"), default="uploading", index=True
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    processing_ms: Mapped[int | None] = mapped_column(Integer)

    # Datos extraídos
    document_type: Mapped[DocumentType | None] = mapped_column(
        literal_enum(DocumentType, "document_type"), index=True
    )
    confidence_score: Mapped[float | None] = mapped_column(Float)
    field_confidences: Mapped[dict[str, float]] = mapped_column(
        MutableDict.as_mutable(json_type()), default=dict
    )
    title: Mapped[str | None] = mapped_column(Text)
    entity_name: Mapped[str | None] = mapped_column(Text)
    document_date: Mapped[date | None] = mapped_column(Date, index=True)
    subtotal: Mapped[float | None] = mapped_column(Money)
    tax_amount: Mapped[float | None] = mapped_column(Money)
    amount: Mapped[float | None] = mapped_column(Money)
    currency: Mapped[str | None] = mapped_column(String(3))
    category: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(35))
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        MutableDict.as_mutable(json_type()), default=dict
    )

    # Claves para detectar duplicados. Se calculan solas al guardar (ver final del módulo).
    entity_name_key: Mapped[str | None] = mapped_column(String(NORMALIZED_KEY_LENGTH))
    invoice_number_key: Mapped[str | None] = mapped_column(String(NORMALIZED_KEY_LENGTH))

    # Revisión humana
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    anomalies: Mapped[list[str]] = mapped_column(MutableList.as_mutable(json_type()), default=list)
    # Aprobar limpia `anomalies`; estas dos columnas conservan lo que pasó, para la
    # auditoría y para que la tasa de automatización no suba al aprobar a mano.
    was_flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    resolved_anomalies: Mapped[list[str]] = mapped_column(
        MutableList.as_mutable(json_type()), default=list
    )
    verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    automation_logs: Mapped[list["AutomationLog"]] = relationship(
        back_populates="document", passive_deletes=True
    )

    __table_args__ = (
        Index("ix_documents_entity_invoice", "entity_name_key", "invoice_number_key"),
        Index("ix_documents_entity_amount_date", "entity_name_key", "amount", "document_date"),
    )

    @hybrid_property
    def status(self) -> str:
        """Estado de negocio. Se deriva de otras columnas, así que no puede contradecirlas."""
        if self.pipeline_stage == "failed":
            return "failed"
        if self.pipeline_stage != "saved":
            return "processing"
        if self.verified_at is not None:
            return "verified"
        return "needs_review" if self.needs_review else "auto_approved"

    @status.inplace.expression
    @classmethod
    def _status_expression(cls) -> Any:
        return case(
            (cls.pipeline_stage == "failed", "failed"),
            (cls.pipeline_stage != "saved", "processing"),
            (cls.verified_at.is_not(None), "verified"),
            (cls.needs_review.is_(True), "needs_review"),
            else_="auto_approved",
        )

    @property
    def file_url(self) -> str | None:
        """Ruta pública del original. El nombre real en disco no sale de la API."""
        return f"/api/documents/{self.id}/file" if self.stored_filename else None


class AutomationRule(Base):
    __tablename__ = "automation_rules"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    match_mode: Mapped[MatchMode] = mapped_column(
        literal_enum(MatchMode, "match_mode"), default="all"
    )
    conditions: Mapped[list[dict[str, Any]]] = mapped_column(
        MutableList.as_mutable(json_type()), default=list
    )
    action_type: Mapped[ActionType] = mapped_column(
        literal_enum(ActionType, "action_type"), default="webhook"
    )
    webhook_url: Mapped[str | None] = mapped_column(Text)
    last_triggered_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    logs: Mapped[list["AutomationLog"]] = relationship(back_populates="rule", passive_deletes=True)


class AutomationLog(Base):
    """Registro de una ejecución. Sobrevive al borrado de la regla y del documento."""

    __tablename__ = "automation_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    rule_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("automation_rules.id", ondelete="SET NULL"), index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), index=True
    )
    # Copias de texto para que el log siga siendo legible tras un borrado.
    rule_name: Mapped[str] = mapped_column(String(120))
    document_title: Mapped[str | None] = mapped_column(Text)

    target_url: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(json_type())
    success: Mapped[bool] = mapped_column(Boolean, default=False)
    status_code: Mapped[int | None] = mapped_column(Integer)
    response_excerpt: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)

    rule: Mapped[AutomationRule | None] = relationship(back_populates="logs")
    document: Mapped[Document | None] = relationship(back_populates="automation_logs")


@event.listens_for(Document, "before_insert")
@event.listens_for(Document, "before_update")
def _sync_duplicate_keys(_mapper: Any, _connection: Any, document: Document) -> None:
    """Mantiene las claves al día también cuando una persona corrige los datos."""
    metadata = document.extra_metadata or {}
    document.entity_name_key = normalize_key(document.entity_name)
    document.invoice_number_key = normalize_key(metadata.get("invoice_number"))
