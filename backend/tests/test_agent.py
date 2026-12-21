from google.genai import types

from services import agent_service
from tests.conftest import model_response


def call(name, call_id="c1", **args):
    function_call = types.FunctionCall(id=call_id, name=name, args=args)
    return types.Part(function_call=function_call, thought_signature=b"firma")


def ask(client, message="¿Cuánto llevamos gastado?", **body):
    return client.post("/api/agent/chat", json={"message": message} | body)


def test_agent_answers_from_the_database(client, gemini, upload):
    upload()
    upload(document_date="2026-10-01", entity_name="Beta")
    december = {"date_from": "2026-12-01", "date_to": "2026-12-31"}
    gemini.responses += [
        model_response(call("get_financial_summary", **december)),
        model_response(types.Part.from_text(text="1.210 € en diciembre.")),
    ]
    history = [
        {"role": "user", "content": "Hola"},
        {"role": "assistant", "content": "Hola, ¿qué necesitas?"},
    ]
    body = ask(client, history=history).json()
    assert body["answer"] == "1.210 € en diciembre."
    assert body["tool_calls"][0]["arguments"] == december
    assert body["tool_calls"][0]["result"]["totals_by_currency"] == [
        {"currency": "EUR", "total": 1210.0, "count": 1}
    ]

    contents = gemini.requests[-1]["contents"]
    assert [content.role for content in contents] == ["user", "model", "user", "model", "user"]
    assert contents[3].parts[0].thought_signature == b"firma"
    answer = contents[4].parts[0].function_response
    assert (answer.id, answer.name) == ("c1", "get_financial_summary")
    assert answer.response == body["tool_calls"][0]["result"]


def test_parallel_calls_and_pending_reviews(client, gemini, upload):
    upload(metadata={"iban": "ES9121000418450200051332"})
    upload()
    gemini.responses += [
        model_response(
            call("get_pending_reviews"),
            call("search_documents", call_id="c2", document_type="factura", limit=1),
        ),
        model_response(types.Part.from_text(text="Hay una duplicada.")),
    ]
    pending, search = ask(client).json()["tool_calls"]
    assert pending["result"]["total_pending"] == 1
    assert "duplicado" in pending["result"]["documents"][0]["anomalies"][0]
    assert search["result"]["total_matches"] == 2
    assert len(search["result"]["documents"]) == 1
    assert "ES91" not in str(pending) + str(search)


def test_invalid_tool_calls_return_an_error_to_the_model(client, gemini):
    gemini.responses += [
        model_response(
            call("borrar_todo"),
            call("search_documents", date_from="ayer"),
            call("search_documents", date_from="2026-12-01", date_to="2026-01-01"),
        ),
        model_response(types.Part.from_text(text="No puedo hacer eso.")),
    ]
    response = ask(client)
    assert response.status_code == 200
    assert all("error" in item["result"] for item in response.json()["tool_calls"])


def test_agent_stops_after_the_last_round(client, gemini):
    rounds = agent_service.MAX_ROUNDS
    gemini.responses += [model_response(call("get_pending_reviews")) for _ in range(rounds)]
    assert ask(client).status_code == 503
    assert len(gemini.requests) == rounds
    mode = gemini.requests[-1]["config"].tool_config.function_calling_config.mode
    assert mode == types.FunctionCallingConfigMode.NONE
