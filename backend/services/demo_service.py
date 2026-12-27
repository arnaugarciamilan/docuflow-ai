"""Demo pública: una copia privada y temporal de la aplicación para cada visitante.

Cada visitante trabaja sobre su propio archivo SQLite, copiado de una plantilla con
documentos de ejemplo. Así no hace falta inicio de sesión, nadie ve lo que sube otra persona
y todo se borra solo tras un rato sin uso.
"""

import logging
import mimetypes
import re
import shutil
import tempfile
import threading
import time
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

import models  # noqa: F401  (registra las tablas en Base.metadata)
from config import BASE_DIR, get_settings
from database import Base, create_sqlite_engine
from demo.seed import DOCUMENTS, RULE
from models import AutomationRule, Document, utcnow
from services import automation_service, storage
from services.guardrails import apply_guardrails

logger = logging.getLogger("docuflow.demo")

SAMPLE_FILES = BASE_DIR / "demo" / "files"
VISITOR_ID = re.compile(r"[0-9a-f]{32}")

UsageKind = Literal["documents", "questions"]
USAGE_LABELS: dict[UsageKind, str] = {"documents": "documentos", "questions": "preguntas"}


class DemoLimitError(Exception):
    """Se ha agotado el uso de IA de la demo. El mensaje se muestra en la interfaz."""


def _session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Workspace:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.engine = create_sqlite_engine(f"sqlite:///{path.as_posix()}")
        self.session_factory = _session_factory(self.engine)
        self.last_used = time.monotonic()
        self.usage: dict[UsageKind, int] = {"documents": 0, "questions": 0}

    def destroy(self) -> None:
        """Borra los archivos subidos y la base de datos del visitante."""
        try:
            with self.session_factory() as session:
                for name in session.scalars(select(Document.stored_filename)):
                    storage.delete_file(name)
            self.engine.dispose()
            self.path.unlink(missing_ok=True)
        except Exception:
            logger.exception("No se ha podido borrar una copia de la demo")


class DemoManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._workspaces: dict[str, Workspace] = {}
        self._folder = Path(tempfile.mkdtemp(prefix="docuflow-demo-"))
        self._template = self._folder / "plantilla.db"
        self._day = date.min
        self._daily: dict[UsageKind, int] = {"documents": 0, "questions": 0}
        self._create_template()

    def close(self) -> None:
        with self._lock:
            for workspace in self._workspaces.values():
                workspace.destroy()
            self._workspaces.clear()
        shutil.rmtree(self._folder, ignore_errors=True)

    def workspace(self, visitor_id: str) -> Workspace:
        with self._lock:
            workspace = self._workspaces.get(visitor_id)
            if workspace is None:
                self._remove_old()
                path = self._folder / f"{uuid.uuid4().hex}.db"
                shutil.copyfile(self._template, path)
                workspace = self._workspaces[visitor_id] = Workspace(path)
            workspace.last_used = time.monotonic()
            return workspace

    def _remove_old(self) -> None:
        settings = get_settings()
        limit = time.monotonic() - settings.demo_session_minutes * 60
        by_age = sorted(self._workspaces.items(), key=lambda item: item[1].last_used)
        excess = len(by_age) - settings.demo_max_visitors + 1
        for index, (visitor_id, workspace) in enumerate(by_age):
            if index < excess or workspace.last_used < limit:
                del self._workspaces[visitor_id]
                workspace.destroy()

    def consume(self, visitor_id: str, kind: UsageKind, amount: int = 1) -> None:
        """Descuenta usos de IA, o lanza DemoLimitError sin descontar nada."""
        settings = get_settings()
        workspace = self.workspace(visitor_id)
        per_visitor, per_day = {
            "documents": (settings.demo_documents_per_visitor, settings.demo_documents_per_day),
            "questions": (settings.demo_questions_per_visitor, settings.demo_questions_per_day),
        }[kind]
        with self._lock:
            if self._day != date.today():
                self._day = date.today()
                self._daily = {"documents": 0, "questions": 0}
            if workspace.usage[kind] + amount > per_visitor:
                left = per_visitor - workspace.usage[kind]
                raise DemoLimitError(
                    f"La demo permite {per_visitor} {USAGE_LABELS[kind]} con IA por visita "
                    f"y te quedan {left}. Los documentos de ejemplo siguen disponibles."
                )
            if self._daily[kind] + amount > per_day:
                raise DemoLimitError(
                    "La demo ha alcanzado su límite diario de IA. Vuelve mañana o explora "
                    "los documentos de ejemplo."
                )
            workspace.usage[kind] += amount
            self._daily[kind] += amount

    def refund(self, visitor_id: str, kind: UsageKind, amount: int) -> None:
        workspace = self.workspace(visitor_id)
        with self._lock:
            workspace.usage[kind] -= amount
            self._daily[kind] -= amount

    def _create_template(self) -> None:
        engine = create_sqlite_engine(f"sqlite:///{self._template.as_posix()}")
        Base.metadata.create_all(engine)
        with _session_factory(engine)() as session:
            session.add(AutomationRule(**RULE))
            session.commit()
            for index, data in enumerate(DOCUMENTS):
                document = _sample_document(index, data)
                document.created_at = utcnow() - timedelta(hours=len(DOCUMENTS) - index)
                session.add(document)
                session.flush()
                apply_guardrails(session, document)
                session.commit()
                automation_service.run_automations(session, document)
        # Cerrar la última conexión vuelca el WAL: el archivo ya se puede copiar entero.
        engine.dispose()


def _sample_document(index: int, data: dict[str, Any]) -> Document:
    fields = dict(data)
    text = fields.pop("text", None)
    filename = fields.pop("filename", None)
    display_name = fields.pop("display_name", filename)
    common = {"id": uuid.uuid4(), "pipeline_stage": "saved"}
    if text is not None:
        content = text.encode()
        return Document(
            **common,
            **fields,
            source_type="text",
            mime_type="text/plain",
            raw_text=text,
            file_size=len(content),
            content_hash=storage.hash_content(content),
        )
    content = (SAMPLE_FILES / filename).read_bytes()
    return Document(
        **common,
        **fields,
        source_type="file",
        original_filename=display_name,
        stored_filename=storage.store_sample(f"{index}-{filename}", content),
        mime_type=mimetypes.guess_type(filename)[0] or "application/pdf",
        file_size=len(content),
        content_hash=storage.hash_content(content),
    )


_manager: DemoManager | None = None


def start() -> None:
    global _manager
    _manager = DemoManager()


def stop() -> None:
    global _manager
    if _manager is not None:
        _manager.close()
        _manager = None


def manager() -> DemoManager:
    if _manager is None:
        raise RuntimeError("La demo no está iniciada.")
    return _manager


def valid_visitor_id(value: str | None) -> bool:
    return value is not None and VISITOR_ID.fullmatch(value) is not None
