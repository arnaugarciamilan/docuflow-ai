"""Motor SQLAlchemy, sesiones y fallback automático de PostgreSQL a SQLite."""

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import Engine, MetaData, create_engine, event, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import Settings, get_settings

logger = logging.getLogger("docuflow.database")

DatabaseBackend = Literal["postgresql", "sqlite"]

# Nombres deterministas de índices y restricciones: necesarios para migraciones futuras.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


@dataclass(frozen=True)
class DatabaseState:
    engine: Engine
    backend: DatabaseBackend
    using_fallback: bool


def _normalize_postgres_url(url: str) -> str:
    """Acepta `postgres://` y `postgresql://` y fuerza el driver psycopg 3."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def _configure_sqlite(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    try:
        # SQLite no aplica las claves foráneas salvo que se pida en cada conexión.
        cursor.execute("PRAGMA foreign_keys=ON")
        # Espera en lugar de fallar si otra tarea está escribiendo.
        cursor.execute("PRAGMA busy_timeout=10000")
        # Permite leer mientras se procesa un lote en segundo plano.
        cursor.execute("PRAGMA journal_mode=WAL")
    finally:
        cursor.close()


def _create_sqlite_engine(url: str) -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False})
    event.listen(engine, "connect", _configure_sqlite)
    return engine


def _create_postgres_engine(url: str, connect_timeout: int) -> Engine:
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        connect_args={"connect_timeout": connect_timeout},
    )


def build_database(settings: Settings) -> DatabaseState:
    """Elige la base de datos disponible comprobando la conexión de verdad."""
    if settings.database_url is None:
        logger.info("DATABASE_URL vacío: se usa SQLite en %s", settings.sqlite_path)
        return DatabaseState(_create_sqlite_engine(settings.sqlite_url), "sqlite", False)

    url = _normalize_postgres_url(settings.database_url.get_secret_value())
    if url.startswith("sqlite"):
        return DatabaseState(_create_sqlite_engine(url), "sqlite", False)
    if not url.startswith("postgresql+psycopg://"):
        raise ValueError("DATABASE_URL debe ser una URL de PostgreSQL (psycopg) o de SQLite.")

    engine = _create_postgres_engine(url, settings.db_connect_timeout_seconds)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except OperationalError as exc:
        engine.dispose()
        if not settings.db_fallback_to_sqlite:
            raise
        reason = str(exc.orig).strip().splitlines()[0] if exc.orig else "sin detalle"
        logger.warning(
            "PostgreSQL no disponible (%s). Se usa SQLite en %s", reason, settings.sqlite_path
        )
        return DatabaseState(_create_sqlite_engine(settings.sqlite_url), "sqlite", True)

    logger.info("Conectado a PostgreSQL")
    return DatabaseState(engine, "postgresql", False)


database = build_database(get_settings())
engine = database.engine
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    """Crea las tablas que falten. No modifica las que ya existen."""
    import models  # noqa: F401  (registra los modelos en Base.metadata)

    Base.metadata.create_all(bind=engine)


def get_db() -> Iterator[Session]:
    """Dependencia de FastAPI: una sesión por petición, con rollback si algo falla."""
    session = SessionLocal()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
