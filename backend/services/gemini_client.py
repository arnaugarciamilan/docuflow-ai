"""Cliente de Gemini compartido por el extractor y el agente."""

import logging
from functools import lru_cache

import httpx
from google import genai
from google.genai import errors, types

from config import get_settings

logger = logging.getLogger("docuflow.gemini")


class AIServiceError(Exception):
    """Fallo de la IA con un mensaje que se puede enseñar a la persona usuaria."""


@lru_cache
def get_client() -> genai.Client:
    settings = get_settings()
    if settings.gemini_api_key is None:
        raise AIServiceError("Falta GEMINI_API_KEY en el archivo .env del backend.")
    return genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(
            timeout=settings.gemini_timeout_seconds * 1000,
            # El plan gratuito devuelve 429 con facilidad al procesar un lote.
            retry_options=types.HttpRetryOptions(
                attempts=4,
                initial_delay=2.0,
                max_delay=20.0,
                http_status_codes=[429, 500, 502, 503, 504],
            ),
        ),
    )


def generate(
    contents: types.ContentListUnion, config: types.GenerateContentConfig
) -> types.GenerateContentResponse:
    """Llama al modelo y traduce los errores técnicos a mensajes comprensibles."""
    client = get_client()
    try:
        return client.models.generate_content(
            model=get_settings().gemini_model, contents=contents, config=config
        )
    except errors.APIError as exc:
        logger.warning("Error de Gemini: %s %s", exc.code, exc.status)
        raise AIServiceError(_describe_api_error(exc)) from exc
    except Exception as exc:
        # Según la versión instalada, el SDK usa httpx o httpx2 para la red.
        if isinstance(exc, (httpx.HTTPError, OSError)) or type(exc).__module__.startswith("httpx"):
            logger.warning("Error de red con Gemini: %s", type(exc).__name__)
            raise AIServiceError("No se pudo conectar con Gemini. Inténtalo de nuevo.") from exc
        raise


def _describe_api_error(exc: errors.APIError) -> str:
    if exc.code in (401, 403) or "API key" in (exc.message or ""):
        return "Gemini ha rechazado la clave. Revisa GEMINI_API_KEY."
    if exc.code == 404:
        return f"El modelo '{get_settings().gemini_model}' no existe o no está disponible."
    if exc.code == 429:
        return "Se ha superado el límite de uso de Gemini. Espera un momento y reinténtalo."
    if exc.code == 400:
        return "Gemini no ha podido leer el contenido. Puede estar dañado o protegido."
    return "Gemini no está disponible ahora mismo. Inténtalo de nuevo."
