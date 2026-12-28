"""Pipeline de ingesta: extracción, guardrails, guardado y automatizaciones."""

import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from config import get_settings
from database import SessionLocal
from models import Document
from schemas import DocumentExtraction
from services import ai_extractor, automation_service, storage
from services.gemini_client import AIServiceError
from services.guardrails import apply_guardrails

logger = logging.getLogger("docuflow.pipeline")

# Dos facturas iguales subidas a la vez no se verían entre sí si se validaran en paralelo.
_validation_lock = threading.Lock()
_executor: ThreadPoolExecutor | None = None


def start() -> None:
    global _executor
    _executor = ThreadPoolExecutor(
        max_workers=get_settings().pipeline_workers, thread_name_prefix="pipeline"
    )


def stop() -> None:
    global _executor
    if _executor is not None:
        _executor.shutdown(wait=True, cancel_futures=True)
        _executor = None


def submit(document_id: uuid.UUID, session_factory: sessionmaker[Session]) -> None:
    if _executor is None:
        raise RuntimeError("El pipeline no está iniciado.")
    _executor.submit(process_document, document_id, session_factory)


def submit_automations(document_id: uuid.UUID, session_factory: sessionmaker[Session]) -> None:
    """Dispara las reglas en segundo plano: un webhook lento no debe frenar la revisión."""
    if _executor is None:
        raise RuntimeError("El pipeline no está iniciado.")
    _executor.submit(_run_automations, document_id, session_factory)


def recover_interrupted() -> int:
    """Marca como fallidos los documentos a medias tras un reinicio, para poder reintentarlos."""
    with SessionLocal() as session:
        result = session.execute(
            update(Document)
            .where(Document.pipeline_stage.not_in(("saved", "failed")))
            .values(
                pipeline_stage="failed",
                error_message="El servidor se reinició durante el proceso. Reinténtalo.",
            )
        )
        session.commit()
        return result.rowcount


def process_document(document_id: uuid.UUID, session_factory: sessionmaker[Session]) -> None:
    with session_factory() as session:
        document = session.get(Document, document_id)
        if document is None:
            return
        started = time.perf_counter()
        try:
            _extract_and_save(session, document, started)
        except Exception as exc:
            session.rollback()
            if isinstance(exc, AIServiceError):
                message = str(exc)
            else:
                logger.exception("Error al procesar el documento %s", document_id)
                message = "Error interno al procesar el documento."
            _mark_failed(session, document_id, message)
            return

    _run_automations(document_id, session_factory)


def _run_automations(document_id: uuid.UUID, session_factory: sessionmaker[Session]) -> None:
    """El documento ya está guardado: un fallo aquí no debe marcarlo como erróneo."""
    with session_factory() as session:
        document = session.get(Document, document_id)
        if document is None:
            return
        try:
            automation_service.run_automations(session, document)
        except Exception:
            session.rollback()
            logger.exception("Error en las automatizaciones del documento %s", document_id)


def _extract_and_save(session: Session, document: Document, started: float) -> None:
    document.pipeline_stage = "extracting"
    session.commit()
    if document.raw_text is not None:
        extraction = ai_extractor.extract_from_text(document.raw_text)
    elif document.stored_filename is not None:
        data = storage.path_for(document.stored_filename).read_bytes()
        extraction = ai_extractor.extract_from_file(data, document.mime_type)
    else:
        raise RuntimeError("El documento no tiene contenido.")

    apply_extraction(document, extraction)
    document.pipeline_stage = "validating"
    session.commit()

    with _validation_lock:
        apply_guardrails(session, document)
        document.processing_ms = round((time.perf_counter() - started) * 1000)
        document.pipeline_stage = "saved"
        session.commit()


def apply_extraction(document: Document, extraction: DocumentExtraction) -> None:
    # Un título escrito por la persona al pegar el texto tiene prioridad.
    user_title = document.title
    for name, value in extraction.model_dump().items():
        setattr(document, name, value)
    if user_title:
        document.title = user_title


def _mark_failed(session: Session, document_id: uuid.UUID, message: str) -> None:
    session.execute(
        update(Document)
        .where(Document.id == document_id)
        .values(pipeline_stage="failed", error_message=message)
    )
    session.commit()
