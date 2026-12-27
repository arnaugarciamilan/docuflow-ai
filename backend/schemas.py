"""Contratos Pydantic v2: salida de Gemini, dominio y API REST.

Hay dos esquemas de extracción a propósito:

* `GeminiExtraction` es lo que se envía a Gemini como `response_schema`. La API de Gemini
  Developer no admite diccionarios libres (`additionalProperties`), así que todo es explícito.
* `DocumentExtraction` es el contrato de dominio que usa el resto del backend, con
  `field_confidences` y `extra_metadata` como diccionarios.

`GeminiExtraction.to_domain()` convierte el primero en el segundo.
"""

import math
import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    HttpUrl,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

# ---------------------------------------------------------------------------
# Vocabulario compartido con models.py
# ---------------------------------------------------------------------------

DocumentType = Literal["factura", "curriculum", "correo", "contrato", "otro"]
SourceType = Literal["file", "text"]
PipelineStage = Literal["uploading", "extracting", "validating", "saved", "failed"]
DocumentStatus = Literal["processing", "needs_review", "auto_approved", "verified", "failed"]
MatchMode = Literal["all", "any"]
ActionType = Literal["webhook", "internal_test"]
RuleField = Literal[
    "document_type",
    "entity_name",
    "category",
    "currency",
    "language",
    "subtotal",
    "tax_amount",
    "amount",
    "confidence_score",
    "needs_review",
]
RuleOperator = Literal["eq", "neq", "gt", "gte", "lt", "lte", "contains"]

# ---------------------------------------------------------------------------
# Limpieza de valores
# ---------------------------------------------------------------------------

MAX_MONEY = 1_000_000_000_000  # Límite de Numeric(14, 2)
CURRENCY_SYMBOLS = {"€": "EUR", "$": "USD", "£": "GBP", "¥": "JPY", "EURO": "EUR", "EUROS": "EUR"}


def _clean_text(value: object) -> object:
    """Quita espacios y bytes nulos (PostgreSQL los rechaza). Un texto vacío es None."""
    if isinstance(value, str):
        return value.replace("\x00", "").strip() or None
    return value


def _clean_currency(value: object) -> object:
    value = _clean_text(value)
    if isinstance(value, str):
        upper = value.upper()
        return CURRENCY_SYMBOLS.get(upper, upper)
    return value


def _round_money(value: float) -> float:
    return round(value, 2)


OptionalText = Annotated[str | None, BeforeValidator(_clean_text)]
CurrencyCode = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
OptionalCurrency = Annotated[CurrencyCode | None, BeforeValidator(_clean_currency)]
OptionalLanguage = Annotated[
    Annotated[str, Field(max_length=35)] | None, BeforeValidator(_clean_text)
]
Money = Annotated[
    float,
    Field(gt=-MAX_MONEY, lt=MAX_MONEY, allow_inf_nan=False),
    AfterValidator(_round_money),
]
Confidence = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]


def _safe_confidence(value: float) -> float:
    """Lleva la confianza a 0-1. Un 95 se interpreta como 95 %."""
    if not math.isfinite(value) or value < 0:
        return 0.0
    if value <= 1:
        return value
    return value / 100 if value <= 100 else 0.0


def _safe_money(value: float | None) -> float | None:
    if value is None or not math.isfinite(value) or abs(value) >= MAX_MONEY:
        return None
    return value


def _safe_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _safe_currency(value: str | None) -> str | None:
    try:
        return TypeAdapter(OptionalCurrency).validate_python(value)
    except ValidationError:
        return None


# ---------------------------------------------------------------------------
# Contrato de dominio
# ---------------------------------------------------------------------------


class DocumentExtraction(BaseModel):
    """Datos extraídos de un documento, ya normalizados."""

    document_type: DocumentType
    confidence_score: Confidence
    field_confidences: dict[str, Confidence] = Field(default_factory=dict)
    title: OptionalText = None
    entity_name: OptionalText = None
    document_date: date | None = None
    subtotal: Money | None = None
    tax_amount: Money | None = None
    amount: Money | None = None
    currency: OptionalCurrency = None
    category: OptionalText = None
    summary: OptionalText = None
    language: OptionalLanguage = None
    extra_metadata: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Contrato con Gemini (response_schema)
# ---------------------------------------------------------------------------
# Los campos opcionales no llevan valor por defecto a propósito: así el esquema los marca
# como obligatorios y admite null, y el modelo tiene que pronunciarse sobre cada uno.


class GeminiFieldConfidences(BaseModel):
    entity_name: float = Field(description="Confianza en entity_name, de 0.0 a 1.0")
    document_date: float = Field(description="Confianza en document_date, de 0.0 a 1.0")
    amount: float = Field(description="Confianza en amount, de 0.0 a 1.0")
    category: float = Field(description="Confianza en category, de 0.0 a 1.0")


class GeminiMetadataEntry(BaseModel):
    key: str = Field(description="Nombre del dato en snake_case, por ejemplo due_date")
    value: str = Field(description="Valor tal como aparece en el documento")


class GeminiMetadata(BaseModel):
    invoice_number: str | None = Field(description="Número de factura")
    iban: str | None = Field(description="IBAN de pago")
    nif_cif: str | None = Field(description="NIF o CIF del emisor")
    withholding_amount: float | None = Field(
        description="Retención de IRPF que se resta del total, en positivo"
    )
    skills: list[str] | None = Field(description="Competencias, solo en currículums")
    years_experience: float | None = Field(
        description="Años de experiencia profesional, solo en currículums"
    )
    urgency: Literal["baja", "media", "alta"] | None = Field(
        description="Urgencia, solo en correos"
    )
    action_required: str | None = Field(description="Acción que pide el documento, si la hay")
    other: list[GeminiMetadataEntry] = Field(
        description="Otros datos relevantes que no encajan en los campos anteriores"
    )


class GeminiExtraction(BaseModel):
    document_type: DocumentType = Field(description="Tipo de documento")
    confidence_score: float = Field(description="Confianza global, de 0.0 a 1.0")
    field_confidences: GeminiFieldConfidences
    title: str = Field(description="Título breve y descriptivo")
    entity_name: str | None = Field(
        description="Emisor de la factura, candidato, remitente o parte principal del contrato"
    )
    document_date: str | None = Field(description="Fecha del documento en formato YYYY-MM-DD")
    subtotal: float | None = Field(description="Base imponible, sin impuestos")
    tax_amount: float | None = Field(description="Importe total de impuestos")
    amount: float | None = Field(description="Importe total impreso en el documento")
    currency: str | None = Field(description="Código ISO 4217, por ejemplo EUR")
    category: str | None = Field(
        description="Categoría de negocio, por ejemplo Software, Suministros o Marketing"
    )
    summary: str = Field(description="Resumen de una a tres frases")
    language: str | None = Field(description="Código ISO 639-1 del idioma, por ejemplo es")
    extra_metadata: GeminiMetadata

    def to_domain(self) -> DocumentExtraction:
        """Normaliza la respuesta. Un valor ilegible pasa a None y lo señala el guardrail."""
        metadata: dict[str, Any] = {}
        for entry in self.extra_metadata.other:
            key = entry.key.strip()
            value = _clean_text(entry.value)
            if key and value is not None:
                metadata[key] = value
        # Los campos conocidos van después para que `other` no pueda sobrescribirlos.
        for key, value in self.extra_metadata.model_dump(exclude={"other"}).items():
            value = _clean_text(value)
            if value is not None and value != []:
                metadata[key] = value

        return DocumentExtraction(
            document_type=self.document_type,
            confidence_score=_safe_confidence(self.confidence_score),
            field_confidences={
                name: _safe_confidence(value)
                for name, value in self.field_confidences.model_dump().items()
            },
            title=self.title,
            entity_name=self.entity_name,
            document_date=_safe_date(self.document_date),
            subtotal=_safe_money(self.subtotal),
            tax_amount=_safe_money(self.tax_amount),
            amount=_safe_money(self.amount),
            currency=_safe_currency(self.currency),
            category=self.category,
            summary=self.summary,
            language=self.language[:35] if self.language else None,
            extra_metadata=metadata,
        )


# ---------------------------------------------------------------------------
# API: documentos
# ---------------------------------------------------------------------------


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TextIngestRequest(BaseModel):
    text: str = Field(min_length=10, max_length=200_000)
    title: str | None = Field(default=None, max_length=200)

    @field_validator("text")
    @classmethod
    def _text_has_content(cls, value: str) -> str:
        cleaned = value.replace("\x00", "").strip()
        if len(cleaned) < 10:
            raise ValueError("El texto debe tener al menos 10 caracteres.")
        return cleaned


class DocumentListItem(ORMModel):
    """Fila de la tabla: sin texto original ni metadatos, para que el listado sea ligero."""

    id: uuid.UUID
    source_type: SourceType
    original_filename: str | None
    mime_type: str
    file_size: int
    pipeline_stage: PipelineStage
    status: DocumentStatus
    error_message: str | None
    document_type: DocumentType | None
    confidence_score: float | None
    title: str | None
    entity_name: str | None
    document_date: date | None
    amount: float | None
    currency: str | None
    category: str | None
    needs_review: bool
    anomalies: list[str]
    created_at: datetime


class DocumentRead(DocumentListItem):
    """Detalle completo para la vista de revisión."""

    file_url: str | None
    raw_text: str | None
    field_confidences: dict[str, float]
    subtotal: float | None
    tax_amount: float | None
    summary: str | None
    language: str | None
    extra_metadata: dict[str, Any]
    was_flagged: bool
    resolved_anomalies: list[str]
    processing_ms: int | None
    verified_at: datetime | None
    updated_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentListItem]
    total: int
    page: int
    page_size: int


class RejectedFile(BaseModel):
    filename: str
    reason: str


class IngestResponse(BaseModel):
    """Un archivo no válido no impide procesar el resto del lote."""

    accepted: list[DocumentListItem]
    rejected: list[RejectedFile] = Field(default_factory=list)


class DocumentUpdate(BaseModel):
    """Correcciones de la persona que revisa.

    Solo se aplican los campos enviados; enviar `null` borra el valor. Con `approve=true`
    (por defecto) se limpian las alertas y el documento pasa a `verified`.
    """

    model_config = ConfigDict(extra="forbid")

    approve: bool = True
    document_type: DocumentType | None = None
    title: OptionalText = None
    entity_name: OptionalText = None
    document_date: date | None = None
    subtotal: Money | None = None
    tax_amount: Money | None = None
    amount: Money | None = None
    currency: OptionalCurrency = None
    category: OptionalText = None
    summary: OptionalText = None
    language: OptionalLanguage = None
    extra_metadata: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _reject_null_in_required_fields(self) -> Self:
        for name in ("document_type", "extra_metadata"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} no puede ser null.")
        return self

    def changes(self) -> dict[str, Any]:
        """Campos que hay que escribir en la base de datos."""
        return self.model_dump(exclude_unset=True, exclude={"approve"})


class DocumentFilters(BaseModel):
    """Filtros comunes al listado y a la exportación."""

    search: OptionalText = None
    document_type: DocumentType | None = None
    status: DocumentStatus | None = None
    category: OptionalText = None
    date_from: date | None = None
    date_to: date | None = None
    min_amount: float | None = None
    max_amount: float | None = None

    @model_validator(mode="after")
    def _check_ranges(self) -> Self:
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from no puede ser posterior a date_to.")
        if (
            self.min_amount is not None
            and self.max_amount is not None
            and self.min_amount > self.max_amount
        ):
            raise ValueError("min_amount no puede ser mayor que max_amount.")
        return self


class DocumentListQuery(DocumentFilters):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    sort: Literal["created_at", "document_date", "amount", "confidence_score"] = "created_at"
    order: Literal["asc", "desc"] = "desc"


class ExportQuery(DocumentFilters):
    format: Literal["csv", "xlsx"] = "xlsx"


# ---------------------------------------------------------------------------
# API: automatizaciones
# ---------------------------------------------------------------------------

NUMERIC_RULE_FIELDS = frozenset({"subtotal", "tax_amount", "amount", "confidence_score"})
BOOLEAN_RULE_FIELDS = frozenset({"needs_review"})
NUMERIC_OPERATORS = frozenset({"eq", "neq", "gt", "gte", "lt", "lte"})
TEXT_OPERATORS = frozenset({"eq", "neq", "contains"})
BOOLEAN_OPERATORS = frozenset({"eq", "neq"})


class RuleCondition(BaseModel):
    """Condición `campo operador valor`, con el valor convertido al tipo del campo."""

    field: RuleField
    operator: RuleOperator
    value: bool | float | str

    @model_validator(mode="after")
    def _check_types(self) -> Self:
        if self.field in NUMERIC_RULE_FIELDS:
            allowed = NUMERIC_OPERATORS
            self.value = self._as_number(self.value)
        elif self.field in BOOLEAN_RULE_FIELDS:
            allowed = BOOLEAN_OPERATORS
            self.value = self._as_boolean(self.value)
        else:
            allowed = TEXT_OPERATORS
            self.value = self._as_text(self.value)
        if self.operator not in allowed:
            raise ValueError(f"El operador '{self.operator}' no es válido para '{self.field}'.")
        return self

    def _as_number(self, value: bool | float | str) -> float:
        if not isinstance(value, bool):
            try:
                number = float(value)
            except ValueError:
                number = math.nan
            if math.isfinite(number):
                return number
        raise ValueError(f"'{self.field}' necesita un valor numérico.")

    def _as_boolean(self, value: bool | float | str) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
            return value.strip().lower() == "true"
        raise ValueError(f"'{self.field}' necesita true o false.")

    def _as_text(self, value: bool | float | str) -> str:
        if isinstance(value, str) and value.strip():
            return value.strip()
        raise ValueError(f"'{self.field}' necesita un texto.")


class RuleCreate(BaseModel):
    """También se usa en la edición: `PUT` reemplaza la regla completa."""

    name: str = Field(min_length=1, max_length=120)
    description: OptionalText = None
    is_active: bool = True
    match_mode: MatchMode = "all"
    conditions: list[RuleCondition] = Field(min_length=1, max_length=10)
    action_type: ActionType = "webhook"
    webhook_url: HttpUrl | None = None

    @field_validator("name")
    @classmethod
    def _name_has_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("El nombre no puede estar vacío.")
        return value.strip()

    @model_validator(mode="after")
    def _webhook_needs_url(self) -> Self:
        if self.action_type == "webhook" and self.webhook_url is None:
            raise ValueError("Una acción de tipo webhook necesita webhook_url.")
        return self


class RuleToggle(BaseModel):
    is_active: bool


class RuleRead(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    is_active: bool
    match_mode: MatchMode
    conditions: list[RuleCondition]
    action_type: ActionType
    webhook_url: str | None
    last_triggered_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AutomationLogRead(ORMModel):
    id: uuid.UUID
    rule_id: uuid.UUID | None
    document_id: uuid.UUID | None
    rule_name: str
    document_title: str | None
    target_url: str
    payload: dict[str, Any]
    success: bool
    status_code: int | None
    response_excerpt: str | None
    error_message: str | None
    duration_ms: int | None
    created_at: datetime


class AutomationLogListResponse(BaseModel):
    items: list[AutomationLogRead]
    total: int


# ---------------------------------------------------------------------------
# API: agente analítico
# ---------------------------------------------------------------------------


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8_000)


class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2_000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)


class AgentToolCall(BaseModel):
    """Traza de una herramienta: la UI muestra de dónde sale cada cifra."""

    name: str
    arguments: dict[str, Any]
    result: dict[str, Any]


class AgentChatResponse(BaseModel):
    answer: str
    tool_calls: list[AgentToolCall] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# API: analítica y estado del servicio
# ---------------------------------------------------------------------------


class CurrencyTotal(BaseModel):
    currency: str
    total: float


class CategorySpend(BaseModel):
    category: str
    total: float
    count: int


class TypeCount(BaseModel):
    document_type: DocumentType
    count: int


class DashboardKPIs(BaseModel):
    total_processed: int
    pending_review: int
    invoiced_volume_eur: float
    # Los importes en otras divisas se muestran aparte: sumarlos a los euros sería falso.
    other_currencies: list[CurrencyTotal]
    # None cuando aún no hay documentos: no es lo mismo que un 0 %.
    automation_rate: float | None
    estimated_minutes_saved: float


class DashboardResponse(BaseModel):
    kpis: DashboardKPIs
    spend_by_category: list[CategorySpend]
    documents_by_type: list[TypeCount]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
    database: Literal["postgresql", "sqlite"]
    using_fallback: bool
    gemini_configured: bool
    gemini_model: str
    demo: bool
