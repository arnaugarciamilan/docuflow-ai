from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pytest import fixture, mark

import main
from config import get_settings
from dependencies import VISITOR_COOKIE
from services import demo_service
from tests.conftest import PDF, model_response, wait_for


@fixture
def demo(monkeypatch, gemini):
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    with TestClient(main.app) as client:
        yield client


@fixture
def other_visitor(demo):
    return TestClient(main.app)


def documents(client):
    return client.get("/api/documents?page_size=100&sort=created_at&order=asc").json()["items"]


def upload(client, count=1):
    files = [("files", (f"{n}.pdf", PDF + str(n).encode())) for n in range(count)]
    return client.post("/api/documents/upload", files=files)


def test_sample_documents_show_each_guardrail(demo):
    items = {item["original_filename"] or item["title"]: item for item in documents(demo)}
    flagged = {name for name, item in items.items() if item["status"] == "needs_review"}
    assert len(items) == 12
    assert flagged == {"papeleria.pdf", "ticket-comida.jpg", "hosting-diciembre (1).pdf"}
    for item in items.values():
        detail = demo.get(f"/api/documents/{item['id']}").json()
        assert detail["raw_text"] or demo.get(detail["file_url"]).status_code == 200
    logs = demo.get("/api/automations/logs").json()
    # El duplicado también supera los 1.000 €, pero espera a que alguien lo revise.
    assert logs["total"] == 5
    assert all(log["success"] for log in logs["items"])


def test_visitors_are_isolated(demo, other_visitor, gemini):
    gemini.will_extract(entity_name="Dato privado")
    created = upload(demo).json()["accepted"][0]
    assert wait_for(demo, created["id"])["entity_name"] == "Dato privado"
    assert len(documents(demo)) == 13
    assert len(documents(other_visitor)) == 12
    assert other_visitor.get(f"/api/documents/{created['id']}").status_code == 404
    assert other_visitor.get(f"/api/documents/{created['id']}/file").status_code == 404


def test_deleting_a_sample_does_not_affect_others(demo, other_visitor):
    sample = next(item for item in documents(demo) if item["source_type"] == "file")
    assert demo.delete(f"/api/documents/{sample['id']}").status_code == 204
    assert len(documents(demo)) == 11
    assert other_visitor.get(f"/api/documents/{sample['id']}/file").status_code == 200


def test_ai_usage_is_limited_per_visitor_and_per_day(demo, other_visitor, gemini, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "demo_documents_per_visitor", 2)
    monkeypatch.setattr(settings, "demo_documents_per_day", 3)
    assert upload(demo, 3).status_code == 429
    # Un archivo rechazado no gasta uso.
    demo.post("/api/documents/upload", files=[("files", ("x.exe", b"MZ"))])
    for _ in range(3):
        gemini.will_extract()
    for item in upload(demo, 2).json()["accepted"]:
        wait_for(demo, item["id"])
    assert "te quedan 0" in upload(demo).json()["detail"]
    assert upload(other_visitor).status_code == 202
    assert "límite diario" in upload(other_visitor).json()["detail"]


def test_agent_questions_are_limited(demo, gemini, monkeypatch):
    monkeypatch.setattr(get_settings(), "demo_questions_per_visitor", 1)
    gemini.responses.append(model_response({"text": "Hola"}))
    ask = {"message": "¿Qué tal?"}
    assert demo.post("/api/agent/chat", json=ask).status_code == 200
    assert demo.post("/api/agent/chat", json=ask).status_code == 429


def test_external_webhooks_are_not_allowed(demo):
    rule = {
        "name": "x",
        "conditions": [{"field": "amount", "operator": "gt", "value": 1}],
        "action_type": "webhook",
        "webhook_url": "https://ejemplo.com",
    }
    assert demo.post("/api/automations/rules", json=rule).status_code == 403


def test_old_copies_are_removed_with_their_files(demo, gemini, monkeypatch):
    before = set(get_settings().upload_dir.iterdir())
    gemini.will_extract()
    wait_for(demo, upload(demo).json()["accepted"][0]["id"])
    manager = demo_service.manager()
    copy = manager.workspace(demo.cookies[VISITOR_COOKIE]).path
    private = set(get_settings().upload_dir.iterdir()) - before
    monkeypatch.setattr(get_settings(), "demo_max_visitors", 1)
    documents(TestClient(main.app))
    assert not copy.exists()
    assert len(private) == 1
    assert not any(file.exists() for file in private)
    # Si vuelve, empieza de cero.
    assert len(documents(demo)) == 12


@mark.parametrize("cookie", ["../../etc/passwd", "x" * 32, ""])
def test_invalid_cookie_gets_a_new_identity(demo, cookie):
    response = demo.get("/api/documents", headers={"Cookie": f"{VISITOR_COOKIE}={cookie}"})
    assert response.status_code == 200
    assert demo_service.valid_visitor_id(response.cookies[VISITOR_COOKIE])


def test_frontend_is_served_without_hiding_the_api(tmp_path: Path):
    site = tmp_path / "dist"
    (site / "assets").mkdir(parents=True)
    (site / "index.html").write_text("portada")
    (site / "assets" / "app.js").write_text("codigo")
    (tmp_path / "secreto.txt").write_text("secreto")
    app = FastAPI()
    main.mount_frontend(app, site)
    client = TestClient(app)
    assert client.get("/").text == client.get("/cualquier/ruta").text == "portada"
    assert client.get("/assets/app.js").text == "codigo"
    assert client.get("/%2e%2e/secreto.txt").text == "portada"
    assert client.get("/api/no-existe").status_code == 404
