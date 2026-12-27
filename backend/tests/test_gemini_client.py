from google.genai import errors, types
from pytest import mark, raises

from config import get_settings
from services.gemini_client import AIServiceError, generate, get_client
from tests.conftest import model_response

OK = model_response(types.Part.from_text(text="ok"))


def api_error(code):
    return errors.APIError(code, {"error": {"message": "x", "status": "X"}})


def call():
    return generate(contents=["hola"], config=types.GenerateContentConfig())


def models_used(gemini):
    return [request["model"] for request in gemini.requests]


@mark.parametrize("code", [503, 504])
def test_unavailable_model_uses_the_fallback(gemini, code):
    gemini.responses += [api_error(code), OK]
    assert call().text == "ok"
    settings = get_settings()
    assert models_used(gemini) == [settings.gemini_model, settings.gemini_fallback_model]


def test_both_models_fail(gemini):
    gemini.responses += [api_error(504), api_error(504)]
    with raises(AIServiceError, match="tardado demasiado"):
        call()


def test_other_errors_do_not_use_the_fallback(gemini):
    gemini.responses.append(api_error(400))
    with raises(AIServiceError):
        call()
    assert len(gemini.requests) == 1


def test_fallback_can_be_disabled(gemini, monkeypatch):
    monkeypatch.setattr(get_settings(), "gemini_fallback_model", None)
    gemini.responses.append(api_error(504))
    with raises(AIServiceError):
        call()


def test_thinking_level_is_sent(gemini):
    gemini.responses.append(OK)
    call()
    config = gemini.requests[0]["config"]
    assert config.thinking_config.thinking_level == types.ThinkingLevel.LOW


def test_timeouts_are_not_retried():
    get_client.cache_clear()
    options = get_client()._api_client._http_options.retry_options
    assert 504 not in options.http_status_codes
