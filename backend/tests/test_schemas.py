from google import genai
from google.genai import _transformers
from pydantic import ValidationError
from pytest import mark, raises

from models import normalize_key
from schemas import DocumentUpdate, GeminiExtraction, RuleCondition, RuleCreate
from tests.conftest import extraction


def test_sdk_accepts_the_response_schema():
    client = genai.Client(api_key="x")
    schema = _transformers.t_schema(client._api_client, GeminiExtraction)
    assert "amount" in schema.required
    assert schema.properties["amount"].nullable


def test_unreadable_values_become_none():
    raw = extraction(document_date="31/12/2026", currency="bitcoin", amount=1e15)
    result = GeminiExtraction.model_validate(raw).to_domain()
    assert (result.document_date, result.currency, result.amount) == (None, None, None)


def test_values_are_normalized():
    raw = extraction(confidence_score=95, currency="€", entity_name="  Acme ")
    result = GeminiExtraction.model_validate(raw).to_domain()
    assert (result.confidence_score, result.currency, result.entity_name) == (0.95, "EUR", "Acme")


def test_other_metadata_cannot_override_known_fields():
    other = [{"key": "invoice_number", "value": "FALSO"}, {"key": "due_date", "value": "2027"}]
    raw = extraction(metadata={"other": other, "skills": []})
    metadata = GeminiExtraction.model_validate(raw).to_domain().extra_metadata
    assert metadata["invoice_number"] == "F-2026/001"
    assert metadata["due_date"] == "2027"
    assert "skills" not in metadata


def test_normalize_key():
    assert normalize_key("ACMÉ, S.L.") == normalize_key("Acme SL") == "acmesl"
    assert normalize_key(" - ") is None


def test_update_only_includes_sent_fields():
    update = DocumentUpdate(amount=None, title="Nuevo")
    assert update.approve
    assert update.changes() == {"amount": None, "title": "Nuevo"}


@mark.parametrize("body", [{"document_type": None}, {"desconocido": 1}, {"currency": "EU"}])
def test_update_rejects_invalid_fields(body):
    with raises(ValidationError):
        DocumentUpdate(**body)


@mark.parametrize(
    ("field", "operator", "value"),
    [
        ("amount", "contains", 1),
        ("amount", "gt", "mucho"),
        ("amount", "gt", True),
        ("entity_name", "gt", "a"),
        ("needs_review", "eq", 1),
    ],
)
def test_rule_condition_rejects_incompatible_types(field, operator, value):
    with raises(ValidationError):
        RuleCondition(field=field, operator=operator, value=value)


def test_webhook_rule_needs_url():
    with raises(ValidationError):
        RuleCreate(name="x", conditions=[{"field": "amount", "operator": "gt", "value": "1000"}])
