"""Motor de reglas: evalúa condiciones, envía webhooks y guarda cada ejecución."""

import asyncio
import ipaddress
import logging
import socket
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import get_settings
from models import AutomationLog, AutomationRule, Document, utcnow
from schemas import DocumentRead, RuleCondition

logger = logging.getLogger("docuflow.automations")

INTERNAL_TEST_PATH = "/api/webhooks/test"
MAX_RESPONSE_BYTES = 1_000

ASGIApp = Callable[..., Awaitable[None]]
_internal_app: ASGIApp | None = None


def register_internal_app(app: ASGIApp) -> None:
    """Permite probar reglas contra la propia API sin salir a la red."""
    global _internal_app
    _internal_app = app


class BlockedTargetError(Exception):
    """El destino apunta a una red privada o no se puede resolver."""


@dataclass(frozen=True)
class DeliveryResult:
    success: bool
    duration_ms: int
    status_code: int | None = None
    response_excerpt: str | None = None
    error_message: str | None = None


# --- Evaluación de reglas ---------------------------------------------------


def condition_matches(condition: RuleCondition, document: Document) -> bool:
    actual = getattr(document, condition.field)
    # Sin dato no hay coincidencia: "importe distinto de 5" no aplica a un currículum.
    if actual is None:
        return False
    expected = condition.value
    if isinstance(actual, str):
        actual, expected = actual.strip().casefold(), str(expected).casefold()
    match condition.operator:
        case "eq":
            return actual == expected
        case "neq":
            return actual != expected
        case "gt":
            return actual > expected
        case "gte":
            return actual >= expected
        case "lt":
            return actual < expected
        case "lte":
            return actual <= expected
        case "contains":
            return expected in actual


def rule_matches(rule: AutomationRule, document: Document) -> bool:
    results = [
        condition_matches(RuleCondition.model_validate(condition), document)
        for condition in rule.conditions
    ]
    if not results:
        return False
    return all(results) if rule.match_mode == "all" else any(results)


# --- Envío ------------------------------------------------------------------


async def _resolve_public_ip(host: str, port: int) -> str:
    """Resuelve el dominio y rechaza localhost, redes privadas y metadatos de la nube."""
    try:
        records = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise BlockedTargetError("No se pudo resolver el dominio del webhook.") from exc
    addresses = [ipaddress.ip_address(record[4][0]) for record in records]
    for address in addresses:
        mapped = getattr(address, "ipv4_mapped", None)
        candidate = mapped or address
        if not candidate.is_global or candidate.is_multicast:
            raise BlockedTargetError("Destino bloqueado: la URL apunta a una red privada.")
    # IPv4 primero: muchos equipos anuncian IPv6 sin tener salida real.
    return str(min(addresses, key=lambda address: address.version))


async def _post(url: str, payload: dict[str, Any], internal: bool) -> tuple[int, str]:
    settings = get_settings()
    target = httpx.URL(url)
    headers = {"User-Agent": f"DocuFlowAI/{settings.app_version}"}
    extensions: dict[str, Any] = {}
    transport: httpx.AsyncBaseTransport | None = None

    if internal:
        if _internal_app is None:
            raise RuntimeError("El endpoint interno de prueba no está registrado.")
        transport = httpx.ASGITransport(app=_internal_app)
    elif not settings.webhook_allow_private_hosts:
        # Se conecta a la IP ya comprobada. Si se resolviera otra vez, el dominio podría
        # responder con una dirección privada la segunda vez (DNS rebinding).
        port = target.port or (443 if target.scheme == "https" else 80)
        address = await _resolve_public_ip(target.host, port)
        headers["Host"] = target.netloc.decode("ascii")
        extensions["sni_hostname"] = target.raw_host.decode("ascii")
        target = target.copy_with(host=address)

    async with (
        httpx.AsyncClient(
            transport=transport,
            timeout=settings.webhook_timeout_seconds,
            follow_redirects=False,
            trust_env=False,
        ) as client,
        client.stream(
            "POST", target, json=payload, headers=headers, extensions=extensions
        ) as response,
    ):
        body = b""
        async for chunk in response.aiter_bytes():
            body += chunk
            if len(body) >= MAX_RESPONSE_BYTES:
                break
        return response.status_code, body[:MAX_RESPONSE_BYTES].decode("utf-8", errors="replace")


async def deliver(url: str, payload: dict[str, Any], internal: bool) -> DeliveryResult:
    """Envía el webhook. Nunca lanza: cualquier fallo acaba descrito en el log."""
    started = time.perf_counter()

    def elapsed() -> int:
        return round((time.perf_counter() - started) * 1000)

    timeout = get_settings().webhook_timeout_seconds
    try:
        # Límite total: el timeout de httpx es por operación y un servidor lento lo burlaría.
        async with asyncio.timeout(timeout):
            status_code, excerpt = await _post(url, payload, internal)
    except (TimeoutError, httpx.TimeoutException):
        return DeliveryResult(
            False, elapsed(), error_message=f"Sin respuesta en {timeout:g} segundos."
        )
    except BlockedTargetError as exc:
        return DeliveryResult(False, elapsed(), error_message=str(exc))
    except httpx.HTTPError as exc:
        return DeliveryResult(
            False, elapsed(), error_message=f"Error de conexión ({type(exc).__name__})."
        )
    except Exception:
        logger.exception("Error inesperado al enviar un webhook")
        return DeliveryResult(False, elapsed(), error_message="Error interno al enviar.")
    return DeliveryResult(
        success=200 <= status_code < 300,
        duration_ms=elapsed(),
        status_code=status_code,
        response_excerpt=excerpt.replace("\x00", "") or None,
    )


# --- Ejecución --------------------------------------------------------------


def build_payload(rule: AutomationRule, document: dict[str, Any], event: str) -> dict[str, Any]:
    return {
        "event": event,
        "triggered_at": utcnow().isoformat(),
        "rule": {"id": str(rule.id), "name": rule.name},
        "document": document,
    }


def serialize_document(document: Document) -> dict[str, Any]:
    """Datos que salen al exterior. El texto original no se envía."""
    return DocumentRead.model_validate(document).model_dump(
        mode="json", exclude={"raw_text", "error_message", "processing_ms", "pipeline_stage"}
    )


def _execute(
    session: Session,
    rules: list[AutomationRule],
    document_data: dict[str, Any],
    event: str,
    document: Document | None,
) -> list[AutomationLog]:
    targets = [
        INTERNAL_TEST_PATH if rule.action_type == "internal_test" else rule.webhook_url or ""
        for rule in rules
    ]
    payloads = [build_payload(rule, document_data, event) for rule in rules]

    async def deliver_all() -> list[DeliveryResult]:
        return await asyncio.gather(
            *(
                deliver(
                    f"http://docuflow.internal{target}" if internal else target, payload, internal
                )
                for target, payload, internal in (
                    (target, payload, rule.action_type == "internal_test")
                    for target, payload, rule in zip(targets, payloads, rules, strict=True)
                )
            )
        )

    # Se llama siempre desde un hilo de trabajo, donde no hay otro bucle de eventos.
    results = asyncio.run(deliver_all())

    logs = []
    for rule, target, payload, result in zip(rules, targets, payloads, results, strict=True):
        rule.last_triggered_at = utcnow()
        log = AutomationLog(
            rule_id=rule.id,
            document_id=document.id if document else None,
            rule_name=rule.name,
            document_title=document_data.get("title"),
            target_url=target,
            payload=payload,
            success=result.success,
            status_code=result.status_code,
            response_excerpt=result.response_excerpt,
            error_message=result.error_message,
            duration_ms=result.duration_ms,
        )
        session.add(log)
        logs.append(log)
    session.commit()
    return logs


def _asks_for_review(rule: AutomationRule, document: Document) -> bool:
    """La regla pide avisar justo de los documentos pendientes de revisión."""
    conditions = [RuleCondition.model_validate(condition) for condition in rule.conditions]
    return any(
        condition.field == "needs_review" and condition_matches(condition, document)
        for condition in conditions
    )


def run_automations(session: Session, document: Document) -> list[AutomationLog]:
    """Dispara las reglas activas que cumple un documento, al procesarlo o al revisarlo.

    Los datos pendientes de revisión pueden ser erróneos, así que no salen hasta que se
    resuelven. La excepción son las reglas que piden avisar de esa revisión pendiente.
    """
    active = session.scalars(select(AutomationRule).where(AutomationRule.is_active.is_(True)))
    rules = [rule for rule in active if rule_matches(rule, document)]
    if document.needs_review:
        rules = [rule for rule in rules if _asks_for_review(rule, document)]
    # Un documento puede pasar por aquí más de una vez: cada regla se entrega una sola.
    delivered = set(
        session.scalars(
            select(AutomationLog.rule_id).where(
                AutomationLog.document_id == document.id, AutomationLog.success.is_(True)
            )
        )
    )
    rules = [rule for rule in rules if rule.id not in delivered]
    if not rules:
        return []
    return _execute(session, rules, serialize_document(document), "document.processed", document)


SAMPLE_DOCUMENT: dict[str, Any] = {
    "title": "Factura de ejemplo",
    "document_type": "factura",
    "entity_name": "Proveedor de Ejemplo SL",
    "document_date": "2026-01-15",
    "subtotal": 1000.0,
    "tax_amount": 210.0,
    "amount": 1210.0,
    "currency": "EUR",
    "category": "Software",
    "extra_metadata": {"invoice_number": "EJEMPLO-001"},
}


def test_rule(session: Session, rule: AutomationRule) -> AutomationLog:
    """Envía un documento de ejemplo para comprobar el destino."""
    return _execute(session, [rule], SAMPLE_DOCUMENT, "rule.test", None)[0]
