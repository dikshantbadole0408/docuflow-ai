"""Map storage paths to public URLs and back (single source of truth)."""
from __future__ import annotations

from pathlib import Path

from .config import STORAGE_DIR

# Only these top-level storage folders are ever served publicly.
PUBLIC_FOLDERS = {"projects", "exports", "thumbnails", "voiceovers", "music", "media", "uploads"}


def storage_relative(path: str | Path | None) -> str | None:
    if not path:
        return None
    try:
        return Path(path).resolve().relative_to(STORAGE_DIR.resolve()).as_posix()
    except Exception:
        return None


def to_url(path: str | Path | None) -> str | None:
    rel = storage_relative(path)
    if not rel:
        return None
    first = rel.split("/", 1)[0]
    if first not in PUBLIC_FOLDERS:
        return None
    return f"/files/{rel}"


def enrich(record: dict | None, *fields: str) -> dict | None:
    """Add `<field>_url` keys for every storage path field in a record."""
    if record is None:
        return None
    for field in fields:
        if field in record:
            record[f"{field}_url"] = to_url(record.get(field))
    return record


def enrich_many(records: list[dict], *fields: str) -> list[dict]:
    for record in records:
        enrich(record, *fields)
    return records
