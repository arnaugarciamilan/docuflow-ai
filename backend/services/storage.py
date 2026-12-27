"""Validación y guardado de los archivos originales."""

import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from config import get_settings

EXTENSIONS = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "text/plain": ".txt",
}
SAMPLE_PREFIX = "demo-"
TEXT_SUFFIXES = {".txt", ".md", ".eml"}


class InvalidFileError(Exception):
    """El archivo no se puede aceptar. El mensaje se muestra en la interfaz."""


@dataclass(frozen=True)
class StoredFile:
    original_filename: str
    stored_filename: str
    mime_type: str
    size: int
    content_hash: str
    text: str | None


def clean_filename(filename: str | None) -> str:
    """Nombre solo para mostrar: sin rutas ni caracteres de control."""
    name = PurePosixPath((filename or "").replace("\\", "/")).name
    return "".join(char for char in name if char.isprintable())[:200] or "archivo"


def detect_mime_type(data: bytes, filename: str) -> str | None:
    """Decide el tipo por el contenido; la extensión y el navegador pueden mentir."""
    if b"%PDF-" in data[:1024]:
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if Path(filename).suffix.lower() in TEXT_SUFFIXES and b"\x00" not in data:
        return "text/plain"
    return None


def decode_text(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def hash_content(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def store_upload(stream: BinaryIO, filename: str | None) -> StoredFile:
    settings = get_settings()
    name = clean_filename(filename)
    # Se lee un byte de más para saber si se pasa del límite sin cargarlo entero.
    data = stream.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise InvalidFileError(f"Supera el máximo de {settings.max_upload_mb} MB.")
    if not data:
        raise InvalidFileError("El archivo está vacío.")
    mime_type = detect_mime_type(data, name)
    if mime_type is None:
        raise InvalidFileError("Formato no admitido. Usa PDF, JPG, PNG, WEBP o texto.")
    text = None
    if mime_type == "text/plain":
        text = decode_text(data).strip()
        if not text:
            raise InvalidFileError("El archivo no contiene texto.")

    stored_filename = f"{uuid.uuid4().hex}{EXTENSIONS[mime_type]}"
    (settings.upload_dir / stored_filename).write_bytes(data)
    return StoredFile(name, stored_filename, mime_type, len(data), hash_content(data), text)


def path_for(stored_filename: str) -> Path:
    return get_settings().upload_dir / stored_filename


def store_sample(filename: str, data: bytes) -> str:
    """Guarda un archivo de ejemplo, que comparten todos los visitantes de la demo."""
    stored_filename = f"{SAMPLE_PREFIX}{filename}"
    path_for(stored_filename).write_bytes(data)
    return stored_filename


def delete_file(stored_filename: str | None) -> None:
    if stored_filename and not stored_filename.startswith(SAMPLE_PREFIX):
        path_for(stored_filename).unlink(missing_ok=True)
