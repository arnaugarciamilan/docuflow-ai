from google.genai import errors, types
from pytest import mark, raises

from config import get_settings
from services import gemini_client
from services.gemini_client import AIServiceError, generate, get_client
from tests.conftest import model_response

OK = model_response(types.Part.from_text(text="ok"))


def api_error(code):
    return errors.APIError(code, {"error": {"message": "x", "status": "X"}})


def call():
    return generate(contents=["hola"], config=types.GenerateContentConfig())


def models_used(gemini):
    return [request["model"] for request in gemini.requests]


@mark.parametrize("code", [429, 503, 504])
def test_unavailable_model_uses_the_fallback(gemini, code):
    gemini.responses += [api_error(code), OK]
    assert call().text == "ok"
    settings = get_settings()
    assert models_used(gemini) == [settings.gemini_model, settings.gemini_fallback_model]


def test_saturated_model_is_skipped_for_a_while(gemini, monkeypatch):
    gemini.responses += [api_error(504), OK, OK, OK]
    call()
    call()
    settings = get_settings()
    main, fallback = settings.gemini_model, settings.gemini_fallback_model
    assert models_used(gemini) == [main, fallback, fallback]
    monkeypatch.setattr(gemini_client, "_primary_paused_until", 0.0)
    call()
    assert models_used(gemini)[-1] == main


def test_primary_gets_one_short_attempt(gemini):
    gemini.responses += [api_error(504), OK]
    call()
    first, second = (request["config"].http_options for request in gemini.requests)
    assert first.timeout == get_settings().gemini_primary_timeout_seconds * 1000
    assert first.retry_options.attempts == 1
    assert second is None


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
