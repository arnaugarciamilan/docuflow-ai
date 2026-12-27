"""Configuración de la aplicación, leída de variables de entorno y de `.env`."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Aplicación
    app_name: str = "DocuFlow AI"
    app_version: str = "1.0.0"
    environment: Literal["development", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # NoDecode evita que pydantic-settings exija JSON: aceptamos una lista con comas.
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # Base de datos
    database_url: SecretStr | None = None
    db_fallback_to_sqlite: bool = True
    db_connect_timeout_seconds: int = Field(default=3, ge=2, le=60)
    sqlite_path: Path = Path("./docuflow.db")

    # Google Gemini
    gemini_api_key: SecretStr | None = None
    gemini_model: str = Field(default="gemini-3.8-flash", min_length=1)
    # Se usa si el principal está saturado o no responde a tiempo. Vacío lo desactiva.
    gemini_fallback_model: str | None = "gemini-3.5-flash-lite"
    # Lo que se espera al principal antes de pasar al de reserva. Gemini exige 10 s o más.
    gemini_primary_timeout_seconds: int = Field(default=20, ge=10, le=600)
    # Más nivel es más lento: para leer documentos basta con "low".
    gemini_thinking_level: Literal["low", "medium", "high"] = "low"
    gemini_timeout_seconds: int = Field(default=45, ge=10, le=600)

    # Archivos
    upload_dir: Path = Path("./uploads")
    max_upload_mb: int = Field(default=15, ge=1, le=50)
    max_files_per_batch: int = Field(default=20, ge=1, le=100)

    # Pipeline: documentos que se procesan a la vez
    pipeline_workers: int = Field(default=3, ge=1, le=10)

    # Guardrails
    confidence_threshold: float = Field(default=0.78, ge=0.0, le=1.0)
    math_tolerance: float = Field(default=0.05, ge=0.0)

    # Webhooks
    webhook_timeout_seconds: float = Field(default=8.0, gt=0, le=30)
    webhook_allow_private_hosts: bool = False

    # Demo pública: copia temporal para cada visitante y uso limitado de la IA
    demo_mode: bool = False
    demo_session_minutes: int = Field(default=120, ge=5)
    demo_max_visitors: int = Field(default=60, ge=1)
    demo_documents_per_visitor: int = Field(default=5, ge=0)
    demo_questions_per_visitor: int = Field(default=10, ge=0)
    demo_documents_per_day: int = Field(default=40, ge=0)
    demo_questions_per_day: int = Field(default=40, ge=0)

    # Carpeta con el frontend compilado, si lo sirve esta misma aplicación
    static_dir: Path | None = None

    # Analítica
    manual_minutes_per_document: float = Field(default=6.0, ge=0)

    @field_validator(
        "database_url", "gemini_api_key", "gemini_fallback_model", "static_dir", mode="before"
    )
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        """`CLAVE=` en el .env equivale a no haber definido la clave."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        return value

    @field_validator("sqlite_path", "upload_dir", mode="after")
    @classmethod
    def _resolve_from_backend(cls, value: Path) -> Path:
        """Las rutas relativas parten de /backend, no del directorio de ejecución."""
        return value if value.is_absolute() else (BASE_DIR / value).resolve()

    @property
    def gemini_configured(self) -> bool:
        return self.gemini_api_key is not None

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def sqlite_url(self) -> str:
        return f"sqlite:///{self.sqlite_path.as_posix()}"


@lru_cache
def get_settings() -> Settings:
    """Instancia única de configuración, compartida por toda la aplicación."""
    settings = Settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    return settings
