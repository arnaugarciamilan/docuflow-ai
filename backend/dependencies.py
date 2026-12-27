"""Dependencias de FastAPI: sesión de base de datos y límites de la demo pública."""

import uuid
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session, sessionmaker

from config import get_settings
from database import SessionLocal
from services import demo_service
from services.demo_service import UsageKind

VISITOR_COOKIE = "docuflow_demo"


def ensure_visitor(request: Request, response: Response) -> str:
    """Identificador anónimo del visitante. Solo existe en la demo."""
    visitor_id = request.cookies.get(VISITOR_COOKIE)
    if not demo_service.valid_visitor_id(visitor_id):
        visitor_id = uuid.uuid4().hex
        response.set_cookie(
            VISITOR_COOKIE,
            visitor_id,
            httponly=True,
            samesite="lax",
            secure=request.url.scheme == "https",
        )
    return visitor_id


def get_visitor(request: Request, response: Response) -> str | None:
    return ensure_visitor(request, response) if get_settings().demo_mode else None


VisitorId = Annotated[str | None, Depends(get_visitor)]


def get_session_factory(visitor_id: VisitorId) -> sessionmaker[Session]:
    if visitor_id is None:
        return SessionLocal
    return demo_service.manager().workspace(visitor_id).session_factory


SessionFactory = Annotated[sessionmaker[Session], Depends(get_session_factory)]


def get_db(session_factory: SessionFactory) -> Iterator[Session]:
    """Una sesión por petición, con rollback si algo falla."""
    session = session_factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


DbSession = Annotated[Session, Depends(get_db)]


class AIUsage:
    """Contador de usos de IA. Fuera de la demo no limita nada."""

    def __init__(self, visitor_id: VisitorId) -> None:
        self._visitor_id = visitor_id

    def consume(self, kind: UsageKind, amount: int = 1) -> None:
        if self._visitor_id is not None:
            demo_service.manager().consume(self._visitor_id, kind, amount)

    def refund(self, kind: UsageKind, amount: int) -> None:
        if self._visitor_id is not None and amount:
            demo_service.manager().refund(self._visitor_id, kind, amount)


Usage = Annotated[AIUsage, Depends()]
