import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pytest import fixture, mark

from config import get_settings
from services import automation_service
from tests.conftest import wait_for_logs

HIGH_AMOUNT = [
    {"field": "document_type", "operator": "eq", "value": "factura"},
    {"field": "amount", "operator": "gt", "value": 1000},
]


@fixture
def receiver():
    """Servidor HTTP real que recibe los webhooks."""
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append({"body": body, "host": self.headers["Host"]})
            if self.path == "/lento":
                time.sleep(1)
            self.send_response(302 if self.path == "/redirige" else 200)
            self.send_header("Location", "http://127.0.0.1/secreto")
            self.end_headers()
            self.wfile.write(b"x" * 5000)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.handle_error = lambda *args: None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", received
    server.shutdown()
    server.server_close()


@fixture
def allow_private(monkeypatch):
    monkeypatch.setattr(get_settings(), "webhook_allow_private_hosts", True)


def create_rule(client, **overrides):
    body = {"name": "Importe alto", "conditions": HIGH_AMOUNT, "action_type": "internal_test"}
    response = client.post("/api/automations/rules", json=body | overrides)
    assert response.status_code == 201, response.text
    return response.json()


def test_matching_document_triggers_webhook(client, upload, receiver, allow_private):
    url, received = receiver
    create_rule(client, action_type="webhook", webhook_url=f"{url}/hook")
    document = upload()
    log = wait_for_logs(client, 1)[0]
    assert (log["success"], log["status_code"]) == (True, 200)
    assert len(log["response_excerpt"]) == 1000
    assert received[0]["body"] == log["payload"]
    assert received[0]["body"]["document"]["id"] == document["id"]
    assert "raw_text" not in received[0]["body"]["document"]


def test_only_active_matching_rules_run(client, upload):
    disabled = create_rule(client, name="Desactivada")
    client.patch(f"/api/automations/rules/{disabled['id']}", json={"is_active": False})
    create_rule(client, name="Umbral mayor", conditions=[HIGH_AMOUNT[1] | {"value": 5000}])
    create_rule(
        client, name="Cualquiera", match_mode="any", conditions=[HIGH_AMOUNT[0], HIGH_AMOUNT[1]]
    )
    upload(amount=100.0, subtotal=None)
    logs = wait_for_logs(client, 1)
    assert [log["rule_name"] for log in logs] == ["Cualquiera"]
    assert logs[0]["status_code"] == 200


def rule_names(client):
    return [log["rule_name"] for log in client.get("/api/automations/logs").json()["items"]]


REVIEW = {"field": "needs_review", "operator": "eq", "value": True}


@mark.parametrize("approve", [True, False])
def test_flagged_document_waits_for_review(client, upload, receiver, allow_private, approve):
    url, received = receiver
    create_rule(client, action_type="webhook", webhook_url=f"{url}/hook")
    create_rule(client, name="Pendientes", conditions=[REVIEW])
    document = upload(amount=1500.0)
    # El aviso de revisión pendiente sale al momento y, en la misma tanda, nada más.
    assert [log["rule_name"] for log in wait_for_logs(client, 1)] == ["Pendientes"]
    assert received == []

    body = {"amount": 1210.0, "approve": approve}
    client.patch(f"/api/documents/{document['id']}", json=body)
    assert len(wait_for_logs(client, 2)) == 2
    sent = received[0]["body"]["document"]
    assert (sent["amount"], sent["needs_review"]) == (1210.0, False)
    assert sent["status"] == ("verified" if approve else "auto_approved")


def test_rule_that_excludes_pending_documents_also_waits(client, upload):
    create_rule(client, match_mode="any", conditions=[HIGH_AMOUNT[1], REVIEW | {"value": False}])
    create_rule(client, name="Pendientes", conditions=[REVIEW])
    upload(amount=1500.0)
    assert [log["rule_name"] for log in wait_for_logs(client, 1)] == ["Pendientes"]


def test_each_rule_is_delivered_once_per_document(client, upload):
    create_rule(client)
    url = f"/api/documents/{upload()['id']}"
    wait_for_logs(client, 1)
    # Una corrección posterior lo devuelve a revisión y se vuelve a aprobar.
    assert client.patch(url, json={"amount": 1500.0, "approve": False}).json()["needs_review"]
    create_rule(client, name="Nueva")
    client.patch(url, json={"approve": True})
    wait_for_logs(client, 2)
    assert sorted(rule_names(client)) == ["Importe alto", "Nueva"]


def test_missing_value_never_matches(client, upload):
    create_rule(client, conditions=[{"field": "amount", "operator": "neq", "value": 5}])
    create_rule(
        client,
        name="CV",
        conditions=[{"field": "entity_name", "operator": "contains", "value": "ANA"}],
    )
    upload(document_type="curriculum", entity_name="Ana Ruiz", amount=None)
    assert [log["rule_name"] for log in wait_for_logs(client, 1)] == ["CV"]


@mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://localhost:8000/",
        "http://10.0.0.1/",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
    ],
)
def test_private_targets_are_blocked(url):
    result = asyncio.run(automation_service.deliver(url, {}, internal=False))
    assert not result.success
    assert "red privada" in result.error_message


def test_connection_uses_the_checked_address(receiver, monkeypatch):
    url, received = receiver

    async def resolve(host, port):
        return "127.0.0.1"

    monkeypatch.setattr(automation_service, "_resolve_public_ip", resolve)
    target = url.replace("127.0.0.1", "hooks.ejemplo.test")
    result = asyncio.run(automation_service.deliver(target, {"a": 1}, internal=False))
    assert result.success
    assert received[0]["host"] == target.removeprefix("http://")


def test_redirects_are_not_followed(receiver, allow_private):
    url, received = receiver
    result = asyncio.run(automation_service.deliver(f"{url}/redirige", {}, internal=False))
    assert (result.success, result.status_code, len(received)) == (False, 302, 1)


def test_slow_target_times_out(receiver, allow_private, monkeypatch):
    monkeypatch.setattr(get_settings(), "webhook_timeout_seconds", 0.2)
    result = asyncio.run(automation_service.deliver(f"{receiver[0]}/lento", {}, internal=False))
    assert "Sin respuesta" in result.error_message


def test_rule_test_endpoint_and_log_survives_deletion(client):
    rule = create_rule(client)
    log = client.post(f"/api/automations/rules/{rule['id']}/test").json()
    assert log["success"]
    assert log["payload"]["event"] == "rule.test"
    assert client.delete(f"/api/automations/rules/{rule['id']}").status_code == 204
    remaining = client.get("/api/automations/logs").json()["items"]
    assert [item["rule_name"] for item in remaining] == ["Importe alto"]
    assert remaining[0]["rule_id"] is None
