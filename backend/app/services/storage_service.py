"""Storage management: usage reporting and safe cleanup.

Cleanup never touches a final export or a project folder unless the caller
explicitly asks for orphan removal AND confirms it.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

from ..core.config import (
    EXPORTS_DIR,
    LOGS_DIR,
    MEDIA_DIR,
    MUSIC_DIR,
    PROJECTS_DIR,
    STORAGE_DIR,
    TEMP_DIR,
    THUMBNAILS_DIR,
    VOICE_DIR,
    ensure_dirs,
)
from ..core.db import execute, get_setting, log_activity, query_all
from ..core.logging import get_logger

log = get_logger(__name__)

FOLDERS = {
    "projects": PROJECTS_DIR,
    "exports": EXPORTS_DIR,
    "voiceovers": VOICE_DIR,
    "media": MEDIA_DIR,
    "thumbnails": THUMBNAILS_DIR,
    "music": MUSIC_DIR,
    "temp": TEMP_DIR,
    "logs": LOGS_DIR,
}


def _folder_size(path: Path) -> tuple[int, int]:
    total = 0
    files = 0
    if not path.exists():
        return 0, 0
    for item in path.rglob("*"):
        if item.is_file():
            try:
                total += item.stat().st_size
                files += 1
            except OSError:
                continue
    return total, files


def usage() -> dict[str, Any]:
    ensure_dirs()
    folders = {}
    for name, path in FOLDERS.items():
        size, files = _folder_size(path)
        folders[name] = {"bytes": size, "files": files, "path": str(path)}
    disk = shutil.disk_usage(STORAGE_DIR)
    db_file = STORAGE_DIR / "docuflow.db"
    return {
        "storage_dir": str(STORAGE_DIR),
        "folders": folders,
        "total_bytes": sum(f["bytes"] for f in folders.values()),
        "disk_total": disk.total,
        "disk_free": disk.free,
        "disk_used": disk.used,
        "database_bytes": db_file.stat().st_size if db_file.exists() else 0,
        "temp_retention_hours": get_setting("temp_retention_hours", 48),
    }


def cleanup_temp() -> dict[str, Any]:
    """Delete temp render folders and stale log files."""
    ensure_dirs()
    removed = 0
    freed = 0
    for item in TEMP_DIR.iterdir() if TEMP_DIR.exists() else []:
        try:
            size, _ = _folder_size(item) if item.is_dir() else (item.stat().st_size, 1)
            if item.is_dir():
                shutil.rmtree(item, ignore_errors=True)
            else:
                item.unlink(missing_ok=True)
            removed += 1
            freed += size
        except OSError:
            continue
    hours = int(get_setting("temp_retention_hours", 48) or 48)
    cutoff = time.time() - hours * 3600
    for log_file in LOGS_DIR.glob("render_*.log") if LOGS_DIR.exists() else []:
        try:
            if log_file.stat().st_mtime < cutoff:
                freed += log_file.stat().st_size
                log_file.unlink(missing_ok=True)
                removed += 1
        except OSError:
            continue
    log_activity(f"Temp cleanup removed {removed} item(s)", "storage")
    return {"removed": removed, "freed_bytes": freed}


def cleanup_orphans() -> dict[str, Any]:
    """Remove generated files that no project references any more."""
    ensure_dirs()
    referenced: set[str] = set()
    for row in query_all(
        "SELECT image_path AS p FROM scenes WHERE image_path IS NOT NULL"
        " UNION SELECT voice_path FROM scenes WHERE voice_path IS NOT NULL"
        " UNION SELECT path FROM media_assets"
        " UNION SELECT path FROM music_assets"
        " UNION SELECT path FROM exports"
        " UNION SELECT path FROM thumbnails"
        " UNION SELECT final_video_path FROM projects WHERE final_video_path IS NOT NULL"
        " UNION SELECT thumbnail_path FROM projects WHERE thumbnail_path IS NOT NULL"
        " UNION SELECT path FROM subtitles WHERE path IS NOT NULL"
    ):
        if row.get("p"):
            referenced.add(str(Path(row["p"]).resolve()))

    project_ids = {
        int(row["id"]) for row in query_all("SELECT id FROM projects")
    }

    removed = 0
    freed = 0
    for name in ("projects", "thumbnails", "voiceovers"):
        base = FOLDERS[name]
        if not base.exists():
            continue
        for item in base.rglob("*"):
            if not item.is_file():
                continue
            try:
                resolved = str(item.resolve())
                if resolved in referenced:
                    continue
                parts = item.relative_to(base).parts
                if name == "projects" and parts:
                    folder = parts[0]
                    if folder.startswith("project_"):
                        try:
                            pid = int(folder.split("_")[1])
                        except (IndexError, ValueError):
                            pid = None
                        # never touch files of a project that still exists
                        if pid in project_ids:
                            continue
                freed += item.stat().st_size
                item.unlink(missing_ok=True)
                removed += 1
            except OSError:
                continue
    log_activity(f"Orphan cleanup removed {removed} file(s)", "storage")
    return {"removed": removed, "freed_bytes": freed}


def delete_project_files(project_id: int) -> None:
    folder = PROJECTS_DIR / f"project_{project_id:04d}"
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=True)
    thumb = THUMBNAILS_DIR / f"project_{project_id:04d}"
    if thumb.exists():
        shutil.rmtree(thumb, ignore_errors=True)
    for row in query_all(
        "SELECT path FROM exports WHERE project_id = ?", (project_id,)
    ):
        if row.get("path"):
            Path(row["path"]).unlink(missing_ok=True)
