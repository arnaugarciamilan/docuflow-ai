from pytest import mark


def test_correct_invoice_is_approved(upload):
    document = upload()
    assert document["status"] == "auto_approved"
    assert document["anomalies"] == []


@mark.parametrize(("amount", "flagged"), [(1210.05, False), (1210.06, True), (1200.0, True)])
def test_invoice_math_tolerance(upload, amount, flagged):
    document = upload(amount=amount)
    assert document["needs_review"] is flagged
    assert any("no cuadran" in anomaly for anomaly in document["anomalies"]) is flagged


def test_amounts_use_spanish_format(upload):
    assert upload(amount=1200.0)["anomalies"] == [
        "Los importes no cuadran: 1.000,00 + 210,00 = 1.210,00, "
        "pero el total es 1.200,00 (diferencia de 10,00)"
    ]


def test_spanish_withholding_is_subtracted(upload):
    document = upload(amount=1060.0, metadata={"withholding_amount": 150.0})
    assert document["status"] == "auto_approved"


def test_duplicate_by_invoice_number(upload):
    upload()
    document = upload(
        entity_name="Acme SL",
        amount=1210.02,
        document_date="2026-12-02",
        metadata={"invoice_number": "f2026001"},
    )
    assert document["anomalies"] == ["Posible documento duplicado: coincide con «Factura de Acme»"]


def test_duplicate_by_amount_and_date(upload):
    upload(metadata={"invoice_number": None})
    assert upload(metadata={"invoice_number": None})["needs_review"]


def test_different_supplier_is_not_duplicate(upload):
    upload()
    assert not upload(entity_name="Otra Empresa SA")["needs_review"]


def test_same_file_is_duplicate_for_any_type(upload):
    values = {"document_type": "curriculum", "entity_name": "Ana Ruiz"}
    upload(b"%PDF-1.4 el mismo archivo", **values)
    assert upload(b"%PDF-1.4 el mismo archivo", **values)["needs_review"]


@mark.parametrize(("score", "flagged"), [(0.78, False), (0.77, True)])
def test_confidence_threshold(upload, score, flagged):
    assert upload(confidence_score=score)["needs_review"] is flagged


def confidences(**overrides):
    return {"entity_name": 0.98, "document_date": 0.97, "amount": 0.99, "category": 0.8} | overrides


@mark.parametrize(("score", "flagged"), [(0.78, False), (0.77, True)])
def test_doubtful_critical_field_needs_review(upload, score, flagged):
    document = upload(field_confidences=confidences(amount=score))
    assert document["needs_review"] is flagged


def test_doubtful_fields_are_listed(upload):
    document = upload(field_confidences=confidences(document_date=0.4, amount=0.1))
    assert document["anomalies"] == [
        "Datos con confianza baja: fecha (40 %), importe total (10 %) (mínimo 78 %)"
    ]


def test_doubtful_optional_or_missing_fields_are_ignored(upload):
    assert not upload(field_confidences=confidences(category=0.1))["needs_review"]
    # Un currículum no necesita fecha ni importe.
    values = {"document_type": "curriculum", "entity_name": "Ana Ruiz", "amount": None}
    scores = confidences(document_date=0.1, amount=0.0)
    assert not upload(field_confidences=scores, **values)["needs_review"]
    missing = upload(
        document_date=None,
        field_confidences=confidences(document_date=0.0),
        metadata={"invoice_number": "F-2"},
    )
    assert missing["anomalies"] == ["Faltan datos obligatorios: fecha"]


def test_corrected_field_is_no_longer_doubtful(client, upload):
    document = upload(amount=1200.0, field_confidences=confidences(document_date=0.4, amount=0.1))
    url = f"/api/documents/{document['id']}"
    # Reenviar la fecha sin cambiarla no cuenta como corrección.
    body = {"approve": False, "amount": 1210.0, "document_date": document["document_date"]}
    saved = client.patch(url, json=body).json()
    assert saved["anomalies"] == ["Datos con confianza baja: fecha (40 %) (mínimo 78 %)"]
    assert "amount" not in saved["field_confidences"]


def test_missing_critical_fields(upload):
    document = upload(entity_name=None, document_date=None)
    assert document["anomalies"] == ["Faltan datos obligatorios: entidad, fecha"]
