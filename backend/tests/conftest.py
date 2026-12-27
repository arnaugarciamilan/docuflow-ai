"""Entorno de pruebas aislado: base de datos y carpeta temporales, y Gemini simulado."""

import json
import os
import tempfile
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

# La configuración se lee al importar, así que el entorno va antes que el resto.
_TMP = Path(tempfile.mkdtemp(prefix="docuflow-tests-"))
os.environ.update(
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL", ""),
    SQLITE_PATH=str(_TMP / "test.db"),
    UPLOAD_DIR=str(_TMP / "uploads"),
    GEMINI_API_KEY="clave-de-prueba",
    WEBHOOK_ALLOW_PRIVATE_HOSTS="false",
    MAX_UPLOAD_MB="1",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from google.genai import types  # noqa: E402

import main  # noqa: E402
from database import Base, SessionLocal  # noqa: E402
from services import gemini_client  # noqa: E402

PDF = b"%PDF-1.4 contenido de prueba "


def extraction(**overrides: Any) -> dict[str, Any]:
    """Respuesta de Gemini para una factura correcta."""
    metadata = {
        "invoice_number": "F-2026/001",
        "iban": None,
        "nif_cif": "B12345678",
        "withholding_amount": None,
        "skills": None,
        "years_experience": None,
        "urgency": None,
        "action_required": None,
        "other": [],
    } | overrides.pop("metadata", {})
    return {
        "document_type": "factura",
        "confidence_score": 0.95,
        "field_confidences": {
            "entity_name": 0.98,
            "document_date": 0.97,
            "amount": 0.99,
            "category": 0.8,
        },
        "title": "Factura de Acme",
        "entity_name": "ACME, S.L.",
        "document_date": "2026-12-01",
        "subtotal": 1000.0,
        "tax_amount": 210.0,
        "amount": 1210.0,
        "currency": "EUR",
        "category": "Software",
        "summary": "Licencias de software.",
        "language": "es",
        "extra_metadata": metadata,
    } | overrides


def model_response(*parts: types.Part) -> types.GenerateContentResponse:
    content = types.Content(role="model", parts=list(parts))
    return types.GenerateContentResponse(candidates=[types.Candidate(content=content)])


class FakeGemini:
    """Devuelve las respuestas en orden y guarda cada petición recibida."""

    def __init__(self) -> None:
        self.responses: list[Any] = []
        self.requests: list[dict[str, Any]] = []
        self.models = SimpleNamespace(generate_content=self._generate)

    def will_extract(self, **overrides: Any) -> None:
        self.responses.append(
            model_response(types.Part.from_text(text=json.dumps(extraction(**overrides))))
        )

    def _generate(self, **kwargs: Any) -> Any:
        self.requests.append(kwargs | {"contents": list(kwargs["contents"])})
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def gemini(monkeypatch: pytest.MonkeyPatch) -> FakeGemini:
    fake = FakeGemini()
    monkeypatch.setattr(gemini_client, "_primary_paused_until", 0.0)
    monkeypatch.setattr(gemini_client, "get_client", lambda: fake)
    return fake


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(main.app) as test_client:
        yield test_client
    with SessionLocal() as session:
        for table in reversed(Base.metadata.sorted_tables):
            session.execute(table.delete())
        session.commit()


@pytest.fixture
def upload(client: TestClient, gemini: FakeGemini) -> Callable[..., dict[str, Any]]:
    """Sube un PDF, espera a que termine el pipeline y devuelve el detalle."""

    def _upload(content: bytes | None = None, **overrides: Any) -> dict[str, Any]:
        gemini.will_extract(**overrides)
        data = content or PDF + os.urandom(8).hex().encode()
        response = client.post("/api/documents/upload", files=[("files", ("factura.pdf", data))])
        assert response.status_code == 202, response.text
        return wait_for(client, response.json()["accepted"][0]["id"])

    return _upload


def wait_for(client: TestClient, document_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        document = client.get(f"/api/documents/{document_id}").json()
        if document["pipeline_stage"] in ("saved", "failed"):
            return document
        time.sleep(0.02)
    raise AssertionError("El pipeline no ha terminado a tiempo.")


def wait_for_logs(client: TestClient, count: int) -> list[dict[str, Any]]:
    """Las automatizaciones se ejecutan justo después de guardar el documento."""
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        logs = client.get("/api/automations/logs").json()
        if logs["total"] >= count:
            return logs["items"]
        time.sleep(0.02)
    raise AssertionError("No han llegado los logs esperados.")
