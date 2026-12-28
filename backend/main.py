"""API REST de DocuFlow AI."""

import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, File, HTTPException, Query, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import RequestResponseEndpoint
from starlette.requests import Request

from config import get_settings
from database import database, init_db
from dependencies import DbSession, SessionFactory, Usage, ensure_visitor
from models import AutomationLog, AutomationRule, Document, utcnow
from schemas import (
    AgentChatRequest,
    AgentChatResponse,
    AutomationLogListResponse,
    AutomationLogRead,
    DashboardResponse,
    DocumentListItem,
    DocumentListQuery,
    DocumentListResponse,
    DocumentRead,
    DocumentUpdate,
    ExportQuery,
    HealthResponse,
    IngestResponse,
    RejectedFile,
    RuleCreate,
    RuleRead,
    RuleToggle,
    TextIngestRequest,
)
from services import (
    agent_service,
    automation_service,
    demo_service,
    export_service,
    pipeline,
    storage,
)
from services.demo_service import DemoLimitError
from services.document_service import build_dashboard, count_documents, documents_query
from services.gemini_client import AIServiceError
from services.guardrails import apply_guardrails

settings = get_settings()
logging.basicConfig(
    level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
# httpx registra las URL completas, y las de los webhooks suelen llevar un token.
for noisy_logger in ("httpx", "httpx2"):
    logging.getLogger(noisy_logger).setLevel(logging.WARNING)
logger = logging.getLogger("docuflow.api")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    interrupted = pipeline.recover_interrupted()
    if interrupted:
        logger.warning("%d documentos quedaron a medias en el último cierre", interrupted)
    if settings.demo_mode:
        await run_in_threadpool(demo_service.start)
    pipeline.start()
    yield
    pipeline.stop()
    if settings.demo_mode:
        demo_service.stop()


app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
    expose_headers=["Content-Disposition"],
)
automation_service.register_internal_app(app)


@app.exception_handler(AIServiceError)
async def handle_ai_error(_request: Request, exc: AIServiceError) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


@app.exception_handler(DemoLimitError)
async def handle_demo_limit(_request: Request, exc: DemoLimitError) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=status.HTTP_429_TOO_MANY_REQUESTS)


@app.middleware("http")
async def add_headers(request: Request, call_next: RequestResponseEndpoint) -> Response:
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/assets/"):
        # El nombre de estos archivos cambia con su contenido.
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


def find_document(document_id: uuid.UUID, session: DbSession) -> Document:
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Documento no encontrado.")
    return document


def find_rule(rule_id: uuid.UUID, session: DbSession) -> AutomationRule:
    rule = session.get(AutomationRule, rule_id)
    if rule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Regla no encontrada.")
    return rule


CurrentDocument = Annotated[Document, Depends(find_document)]
CurrentRule = Annotated[AutomationRule, Depends(find_rule)]


# --- Estado -----------------------------------------------------------------


@app.get("/api/health", response_model=HealthResponse, tags=["Estado"])
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=settings.app_version,
        database=database.backend,
        using_fallback=database.using_fallback,
        gemini_configured=settings.gemini_configured,
        gemini_model=settings.gemini_model,
        demo=settings.demo_mode,
    )


# --- Ingesta ----------------------------------------------------------------


@app.post(
    "/api/documents/upload",
    response_model=IngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Documentos"],
)
def upload_documents(
    files: Annotated[list[UploadFile], File()],
    session: DbSession,
    session_factory: SessionFactory,
    usage: Usage,
) -> Any:
    """Acepta un lote. El proceso sigue en segundo plano; consulta `pipeline_stage`."""
    if len(files) > settings.max_files_per_batch:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"Máximo {settings.max_files_per_batch} archivos por lote.",
        )
    usage.consume("documents", len(files))
    accepted: list[Document] = []
    rejected: list[RejectedFile] = []
    for file in files:
        try:
            stored = storage.store_upload(file.file, file.filename)
        except storage.InvalidFileError as exc:
            name = storage.clean_filename(file.filename)
            rejected.append(RejectedFile(filename=name, reason=str(exc)))
            continue
        document = Document(
            source_type="file",
            original_filename=stored.original_filename,
            stored_filename=stored.stored_filename,
            mime_type=stored.mime_type,
            file_size=stored.size,
            content_hash=stored.content_hash,
            raw_text=stored.text,
        )
        session.add(document)
        accepted.append(document)
    session.commit()
    usage.refund("documents", len(rejected))

    response = IngestResponse(
        accepted=[DocumentListItem.model_validate(document) for document in accepted],
        rejected=rejected,
    )
    for document in accepted:
        pipeline.submit(document.id, session_factory)
    return response


@app.post(
    "/api/documents/text",
    response_model=DocumentListItem,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Documentos"],
)
def ingest_text(
    body: TextIngestRequest, session: DbSession, session_factory: SessionFactory, usage: Usage
) -> Any:
    usage.consume("documents")
    data = body.text.encode("utf-8")
    document = Document(
        source_type="text",
        mime_type="text/plain",
        file_size=len(data),
        content_hash=storage.hash_content(data),
        raw_text=body.text,
        title=(body.title or "").replace("\x00", "").strip() or None,
    )
    session.add(document)
    session.commit()
    response = DocumentListItem.model_validate(document)
    pipeline.submit(document.id, session_factory)
    return response


# --- Documentos -------------------------------------------------------------


@app.get("/api/documents", response_model=DocumentListResponse, tags=["Documentos"])
def list_documents(query: Annotated[DocumentListQuery, Query()], session: DbSession) -> Any:
    statement = (
        documents_query(query, query.sort, query.order == "desc")
        .offset((query.page - 1) * query.page_size)
        .limit(query.page_size)
    )
    return DocumentListResponse(
        items=[DocumentListItem.model_validate(item) for item in session.scalars(statement)],
        total=count_documents(session, query),
        page=query.page,
        page_size=query.page_size,
    )


# Debe ir antes que /api/documents/{document_id} para que "export" no se lea como un id.
@app.get("/api/documents/export", tags=["Documentos"])
def export_documents(query: Annotated[ExportQuery, Query()], session: DbSession) -> Response:
    documents = session.scalars(documents_query(query)).all()
    if query.format == "csv":
        content, media_type = export_service.to_csv(documents), "text/csv; charset=utf-8"
    else:
        content = export_service.to_xlsx(documents)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    filename = f"docuflow-{date.today().isoformat()}.{query.format}"
    return Response(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/documents/{document_id}", response_model=DocumentRead, tags=["Documentos"])
def read_document(document: CurrentDocument) -> Any:
    return document


@app.get("/api/documents/{document_id}/file", tags=["Documentos"])
def read_document_file(document: CurrentDocument) -> FileResponse:
    if document.stored_filename is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Este documento no tiene archivo.")
    path = storage.path_for(document.stored_filename)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El archivo original ya no existe.")
    return FileResponse(
        path,
        media_type=document.mime_type,
        filename=document.original_filename,
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"},
    )


@app.patch("/api/documents/{document_id}", response_model=DocumentRead, tags=["Documentos"])
def update_document(
    body: DocumentUpdate,
    document: CurrentDocument,
    session: DbSession,
    session_factory: SessionFactory,
) -> Any:
    """Guarda correcciones. Con `approve` se verifica; sin él se repiten los guardrails.

    Al resolver una revisión pendiente se disparan las reglas que estaban en espera.
    """
    if document.pipeline_stage != "saved":
        raise HTTPException(status.HTTP_409_CONFLICT, "El documento aún no se ha procesado.")
    was_pending = document.needs_review
    for name, value in body.changes().items():
        if getattr(document, name) != value:
            # La confianza era del valor de la IA, no del que ha escrito la persona.
            document.field_confidences.pop(name, None)
        setattr(document, name, value)
    if body.approve:
        document.resolved_anomalies = [*document.resolved_anomalies, *document.anomalies]
        document.anomalies = []
        document.needs_review = False
        document.verified_at = utcnow()
    else:
        document.verified_at = None
        apply_guardrails(session, document)
    session.commit()
    if was_pending and not document.needs_review:
        pipeline.submit_automations(document.id, session_factory)
    return document


@app.post(
    "/api/documents/{document_id}/retry",
    response_model=DocumentListItem,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Documentos"],
)
def retry_document(
    document: CurrentDocument, session: DbSession, session_factory: SessionFactory, usage: Usage
) -> Any:
    if document.pipeline_stage != "failed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Solo se reintentan documentos con error.")
    usage.consume("documents")
    document.pipeline_stage = "uploading"
    document.error_message = None
    session.commit()
    response = DocumentListItem.model_validate(document)
    pipeline.submit(document.id, session_factory)
    return response


@app.delete(
    "/api/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Documentos"]
)
def delete_document(document: CurrentDocument, session: DbSession) -> None:
    if document.pipeline_stage not in ("saved", "failed"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Espera a que termine el proceso.")
    stored_filename = document.stored_filename
    session.delete(document)
    session.commit()
    storage.delete_file(stored_filename)


# --- Analítica y agente -----------------------------------------------------


@app.get("/api/analytics/dashboard", response_model=DashboardResponse, tags=["Analítica"])
def dashboard(session: DbSession) -> Any:
    return build_dashboard(session)


@app.post("/api/agent/chat", response_model=AgentChatResponse, tags=["Agente"])
def agent_chat(body: AgentChatRequest, session: DbSession, usage: Usage) -> Any:
    usage.consume("questions")
    return agent_service.chat(session, body)


# --- Automatizaciones -------------------------------------------------------


def _apply_rule(rule: AutomationRule, body: RuleCreate) -> None:
    if settings.demo_mode and body.action_type == "webhook":
        # Sin esto, cualquiera podría usar la demo para enviar peticiones a terceros.
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "En la demo pública solo se permiten pruebas internas."
        )
    for name, value in body.model_dump(mode="json").items():
        setattr(rule, name, value)


@app.get("/api/automations/rules", response_model=list[RuleRead], tags=["Automatizaciones"])
def list_rules(session: DbSession) -> Any:
    return session.scalars(select(AutomationRule).order_by(AutomationRule.created_at.desc())).all()


@app.post(
    "/api/automations/rules",
    response_model=RuleRead,
    status_code=status.HTTP_201_CREATED,
    tags=["Automatizaciones"],
)
def create_rule(body: RuleCreate, session: DbSession) -> Any:
    rule = AutomationRule()
    _apply_rule(rule, body)
    session.add(rule)
    session.commit()
    return rule


@app.put("/api/automations/rules/{rule_id}", response_model=RuleRead, tags=["Automatizaciones"])
def replace_rule(body: RuleCreate, rule: CurrentRule, session: DbSession) -> Any:
    _apply_rule(rule, body)
    session.commit()
    return rule


@app.patch("/api/automations/rules/{rule_id}", response_model=RuleRead, tags=["Automatizaciones"])
def toggle_rule(body: RuleToggle, rule: CurrentRule, session: DbSession) -> Any:
    rule.is_active = body.is_active
    session.commit()
    return rule


@app.delete(
    "/api/automations/rules/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Automatizaciones"],
)
def delete_rule(rule: CurrentRule, session: DbSession) -> None:
    session.delete(rule)
    session.commit()


@app.post(
    "/api/automations/rules/{rule_id}/test",
    response_model=AutomationLogRead,
    tags=["Automatizaciones"],
)
def test_rule(rule: CurrentRule, session: DbSession) -> Any:
    """Envía un documento de ejemplo al destino de la regla y devuelve el resultado."""
    return automation_service.test_rule(session, rule)


@app.get(
    "/api/automations/logs", response_model=AutomationLogListResponse, tags=["Automatizaciones"]
)
def list_logs(
    session: DbSession,
    rule_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Any:
    conditions = [AutomationLog.rule_id == rule_id] if rule_id else []
    logs = session.scalars(
        select(AutomationLog)
        .where(*conditions)
        .order_by(AutomationLog.created_at.desc(), AutomationLog.id)
        .limit(limit)
        .offset(offset)
    )
    total = session.scalar(select(func.count()).select_from(AutomationLog).where(*conditions))
    return AutomationLogListResponse(
        items=[AutomationLogRead.model_validate(log) for log in logs], total=total or 0
    )


@app.post(automation_service.INTERNAL_TEST_PATH, tags=["Automatizaciones"])
def receive_test_webhook(payload: dict[str, Any]) -> dict[str, Any]:
    """Destino de las reglas de tipo `internal_test`: confirma lo que ha recibido."""
    return {"received": True, "event": payload.get("event")}


# --- Frontend ---------------------------------------------------------------


def mount_frontend(target: FastAPI, folder: Path) -> None:
    """Sirve la interfaz compilada, para desplegar todo en un solo servicio."""
    root = folder.resolve()
    target.mount("/assets", StaticFiles(directory=root / "assets"))

    @target.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def frontend(path: str, request: Request) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ruta no encontrada.")
        file = (root / path).resolve()
        if path and file.is_relative_to(root) and file.is_file():
            return FileResponse(file)
        response = FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})
        if settings.demo_mode:
            # Antes de las llamadas a la API, que salen en paralelo y crearían varias copias.
            ensure_visitor(request, response)
        return response


# Al final: la ruta comodín solo recibe lo que no ha encontrado antes.
if settings.static_dir is not None:
    mount_frontend(app, settings.static_dir)
