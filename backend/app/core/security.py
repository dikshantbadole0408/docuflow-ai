"""Security helpers: upload validation, path safety, token encryption at rest."""
from __future__ import annotations

import base64
import os
import secrets
from pathlib import Path

from .config import MAX_UPLOAD_MB, STORAGE_DIR, ensure_dirs
from .logging import get_logger

log = get_logger(__name__)

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
ALLOWED_UPLOAD_EXT = IMAGE_EXT | VIDEO_EXT | AUDIO_EXT

_KEY_FILE = STORAGE_DIR / ".secret_key"


class ValidationError(ValueError):
    """Raised for user-fixable upload / path problems."""


def validate_upload(filename: str, size_bytes: int, kinds: set[str] | None = None) -> str:
    """Validate extension and size. Returns the lower-case suffix."""
    suffix = Path(filename or "").suffix.lower()
    allowed = ALLOWED_UPLOAD_EXT
    if kinds == {"image"}:
        allowed = IMAGE_EXT
    elif kinds == {"video"}:
        allowed = VIDEO_EXT
    elif kinds == {"audio"}:
        allowed = AUDIO_EXT
    elif kinds == {"audio", "video"}:
        allowed = AUDIO_EXT | VIDEO_EXT
    if suffix not in allowed:
        raise ValidationError(
            f"Unsupported file type '{suffix or 'unknown'}'. Allowed: {', '.join(sorted(allowed))}"
        )
    if size_bytes > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValidationError(
            f"File is too large ({size_bytes / 1048576:.1f} MB). Limit is {MAX_UPLOAD_MB} MB."
        )
    if size_bytes == 0:
        raise ValidationError("File is empty.")
    return suffix


def safe_join(base: Path, *parts: str) -> Path:
    """Join and confirm the result stays inside base (path-traversal guard)."""
    candidate = base.joinpath(*parts).resolve()
    base_resolved = base.resolve()
    if base_resolved not in candidate.parents and candidate != base_resolved:
        raise ValidationError("Illegal path.")
    return candidate


def safe_filename(name: str, fallback: str = "file") -> str:
    cleaned = "".join(c for c in Path(name or "").name if c.isalnum() or c in " ._-()")
    cleaned = cleaned.strip().replace(" ", "_")
    return cleaned[:80] or fallback


# --------------------------------------------------------------------------
# Token encryption at rest (Fernet). Key is generated once, chmod 600.
# --------------------------------------------------------------------------
def _load_key() -> bytes:
    ensure_dirs()
    if _KEY_FILE.exists():
        return _KEY_FILE.read_bytes().strip()
    from cryptography.fernet import Fernet

    key = Fernet.generate_key()
    _KEY_FILE.write_bytes(key)
    try:
        os.chmod(_KEY_FILE, 0o600)
    except OSError:  # pragma: no cover - windows
        pass
    log.warning("Generated new local encryption key at %s", _KEY_FILE)
    return key


def encrypt_bytes(data: bytes) -> bytes:
    from cryptography.fernet import Fernet

    return Fernet(_load_key()).encrypt(data)


def decrypt_bytes(data: bytes) -> bytes:
    from cryptography.fernet import Fernet

    return Fernet(_load_key()).decrypt(data)


def write_secret_json(path: Path, payload: str) -> Path:
    """Encrypt a JSON string to disk with owner-only permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encrypt_bytes(payload.encode("utf-8")))
    try:
        os.chmod(path, 0o600)
    except OSError:  # pragma: no cover
        pass
    return path


def read_secret_json(path: Path) -> str:
    return decrypt_bytes(path.read_bytes()).decode("utf-8")


def random_token(n: int = 24) -> str:
    return secrets.token_urlsafe(n)


def mask_secret(value: str | None) -> str:
    if not value:
        return "not set"
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}…{value[-4:]}"


def b64(value: str) -> str:
    return base64.b64encode(value.encode()).decode()
