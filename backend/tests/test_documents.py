import csv
import io

from google.genai import errors
from openpyxl import load_workbook

from database import SessionLocal
from models import Document
from services import pipeline
from tests.conftest import PDF, wait_for


def test_batch_keeps_valid_files(client, gemini):
    gemini.will_extract()
    response = client.post(
        "/api/documents/upload",
        files=[
            ("files", ("buena.pdf", PDF)),
            ("files", ("virus.pdf", b"MZ ejecutable")),
            ("files", ("vacio.pdf", b"")),
            ("files", ("enorme.pdf", PDF + b"x" * 1024 * 1024)),
        ],
    )
    body = response.json()
    assert [item["original_filename"] for item in body["accepted"]] == ["buena.pdf"]
    assert [item["filename"] for item in body["rejected"]] == [
        "virus.pdf",
        "vacio.pdf",
        "enorme.pdf",
    ]
    wait_for(client, body["accepted"][0]["id"])


def test_identical_invoices_in_one_batch_are_detected(client, gemini):
    for _ in range(3):
        gemini.will_extract()
    files = [("files", (f"{n}.pdf", PDF + str(n).encode())) for n in range(3)]
    accepted = client.post("/api/documents/upload", files=files).json()["accepted"]
    results = [wait_for(client, item["id"])["status"] for item in accepted]
    assert sorted(results) == ["auto_approved", "needs_review", "needs_review"]


def test_original_file_is_served_inline(client, upload):
    document = upload(PDF)
    response = client.get(document["file_url"])
    assert response.content == PDF
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("inline")
    assert "stored_filename" not in document


def test_text_ingest_keeps_user_title(client, gemini):
    gemini.will_extract(document_type="correo")
    body = {"text": "Hola, necesito el presupuesto antes del viernes.", "title": "Correo de Ana"}
    document = wait_for(client, client.post("/api/documents/text", json=body).json()["id"])
    assert document["title"] == "Correo de Ana"
    assert document["raw_text"] == body["text"]
    assert document["file_url"] is None


def test_approve_saves_changes_and_keeps_history(client, upload):
    document = upload(amount=1200.0)
    url = f"/api/documents/{document['id']}"
    approved = client.patch(url, json={"amount": 1210.0}).json()
    assert approved["status"] == "verified"
    assert approved["anomalies"] == []
    assert approved["resolved_anomalies"] == document["anomalies"]
    assert client.get("/api/analytics/dashboard").json()["kpis"]["automation_rate"] == 0


def test_saving_without_approval_repeats_guardrails(client, upload):
    url = f"/api/documents/{upload(amount=1200.0)['id']}"
    assert client.patch(url, json={"approve": False}).json()["status"] == "needs_review"
    fixed = client.patch(url, json={"approve": False, "amount": 1210.0}).json()
    assert fixed["status"] == "auto_approved"


def test_failed_document_can_be_retried(client, gemini):
    quota = errors.ClientError(429, {"error": {"message": "quota"}})
    gemini.responses += [quota, quota]
    files = [("files", ("a.pdf", PDF))]
    accepted = client.post("/api/documents/upload", files=files).json()["accepted"]
    document = wait_for(client, accepted[0]["id"])
    assert document["status"] == "failed"
    assert "límite de uso" in document["error_message"]

    gemini.will_extract()
    client.post(f"/api/documents/{document['id']}/retry")
    assert wait_for(client, document["id"])["status"] == "auto_approved"


def test_interrupted_documents_are_recovered(client):
    with SessionLocal() as session:
        session.add(
            Document(source_type="text", mime_type="text/plain", pipeline_stage="extracting")
        )
        session.commit()
    assert pipeline.recover_interrupted() == 1
    assert client.get("/api/documents?status=failed").json()["total"] == 1


def test_filters_and_pagination(client, upload):
    upload(entity_name="Gestoría 100%", amount=50.0, subtotal=None)
    upload(entity_name="Hosting Norte", amount=900.0, subtotal=None, document_date="2026-11-05")
    upload(document_type="curriculum", entity_name="Ana Ruiz", amount=None)

    def total(query: str) -> int:
        return client.get(f"/api/documents?{query}").json()["total"]

    assert total("search=hosting") == 1
    assert total("search=%25") == 1
    assert total("search=f2026/001") == 3
    assert total("document_type=factura&min_amount=100") == 1
    assert total("date_from=2026-11-01&date_to=2026-11-30") == 1
    page = client.get("/api/documents?page=2&page_size=2&sort=amount").json()
    assert (len(page["items"]), page["total"]) == (1, 3)
    assert client.get("/api/documents?date_from=2026-12-01&date_to=2026-01-01").status_code == 422


def test_delete_removes_the_file(client, upload):
    document = upload()
    assert client.delete(f"/api/documents/{document['id']}").status_code == 204
    assert client.get(document["file_url"]).status_code == 404


def test_csv_export_neutralizes_formulas(client, upload):
    upload(entity_name='=HYPERLINK("http://malo")', amount=1210.0)
    content = client.get("/api/documents/export?format=csv").content
    assert content.startswith(b"\xef\xbb\xbf")
    row = next(csv.DictReader(io.StringIO(content.decode("utf-8-sig")), delimiter=";"))
    assert row["Entidad"].startswith("'=")
    assert row["Total"] == "1210,00"


def test_xlsx_export_has_styles_and_real_types(client, upload):
    upload(entity_name="=1+1")
    upload(document_type="curriculum", amount=None)
    content = client.get("/api/documents/export?format=xlsx&document_type=factura").content
    sheet = load_workbook(io.BytesIO(content)).active
    assert sheet.max_row == 2
    assert sheet["A1"].font.bold
    assert (sheet["C2"].value, sheet["C2"].data_type) == ("=1+1", "s")
    assert sheet["H2"].value == 1210
    assert sheet["E2"].is_date


def test_dashboard_separates_currencies(client, upload):
    assert client.get("/api/analytics/dashboard").json()["kpis"]["automation_rate"] is None
    upload()
    upload(entity_name="US Corp", currency="USD", metadata={"invoice_number": "US1"})
    upload(entity_name="Beta", confidence_score=0.5, category="Marketing")
    body = client.get("/api/analytics/dashboard").json()
    assert body["kpis"]["invoiced_volume_eur"] == 2420
    assert body["kpis"]["other_currencies"] == [{"currency": "USD", "total": 1210}]
    assert round(body["kpis"]["automation_rate"], 2) == 0.67
    assert {row["category"] for row in body["spend_by_category"]} == {"Software", "Marketing"}
