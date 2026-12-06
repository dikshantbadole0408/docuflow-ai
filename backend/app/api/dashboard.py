"""Dashboard aggregate endpoint."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter

from ..core.db import query_all, query_one
from ..core.files import enrich, enrich_many
from ..services import storage_service

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


@router.get("")
def dashboard() -> dict[str, Any]:
    projects = query_all("SELECT * FROM projects ORDER BY updated_at DESC")
    exports = query_all(
        "SELECT e.*, p.title AS project_title FROM exports e JOIN projects p"
        " ON p.id = e.project_id ORDER BY e.id DESC LIMIT 8"
    )
    for row in exports:
        row["exists"] = Path(row["path"]).exists()

    total_projects = len(projects)
    completed = len([p for p in projects if p["status"] in ("rendered", "published")])
    pending = total_projects - completed

    export_totals = query_one(
        "SELECT COUNT(*) AS count, COALESCE(SUM(duration_sec),0) AS duration,"
        " COALESCE(SUM(size_bytes),0) AS bytes FROM exports"
    ) or {"count": 0, "duration": 0, "bytes": 0}

    jobs = query_all("SELECT started_at, finished_at, status, total_duration FROM render_jobs")
    render_seconds = 0
    for job in jobs:
        started, finished = _parse(job["started_at"]), _parse(job["finished_at"])
        if started and finished:
            render_seconds += max(0, (finished - started).total_seconds())

    activity = query_all(
        "SELECT a.*, p.title AS project_title FROM activity_log a"
        " LEFT JOIN projects p ON p.id = a.project_id ORDER BY a.id DESC LIMIT 14"
    )

    # last 6 months production chart
    now = datetime.now(timezone.utc)
    months: list[dict[str, Any]] = []
    for offset in range(5, -1, -1):
        year = now.year
        month = now.month - offset
        while month <= 0:
            month += 12
            year -= 1
        label = datetime(year, month, 1).strftime("%b")
        created = len([
            p for p in projects
            if (dt := _parse(p["created_at"])) and dt.year == year and dt.month == month
        ])
        rendered = len([
            e for e in query_all("SELECT created_at FROM exports")
            if (dt := _parse(e["created_at"])) and dt.year == year and dt.month == month
        ])
        months.append({"month": label, "created": created, "rendered": rendered})

    status_counts = Counter(p["status"] for p in projects)
    language_counts = Counter(p["language"] for p in projects)

    usage = storage_service.usage()

    recent = enrich_many(
        [{k: v for k, v in p.items()} for p in projects[:6]],
        "final_video_path", "thumbnail_path",
    )

    return {
        "stats": {
            "total_projects": total_projects,
            "completed_projects": completed,
            "pending_projects": pending,
            "total_video_seconds": round(float(export_totals["duration"] or 0), 1),
            "total_exports": int(export_totals["count"] or 0),
            "total_output_bytes": int(export_totals["bytes"] or 0),
            "render_time_seconds": round(render_seconds, 1),
            "storage_bytes": usage["total_bytes"],
            "disk_free_bytes": usage["disk_free"],
            "disk_total_bytes": usage["disk_total"],
        },
        "recent_projects": recent,
        "recent_exports": exports,
        "activity": activity,
        "chart": months,
        "status_counts": dict(status_counts),
        "language_counts": dict(language_counts),
        "storage": usage,
        "rendering": len([j for j in jobs if j["status"] == "running"]),
    }


@router.get("/activity")
def all_activity(limit: int = 50) -> list[dict[str, Any]]:
    return query_all(
        "SELECT a.*, p.title AS project_title FROM activity_log a"
        " LEFT JOIN projects p ON p.id = a.project_id ORDER BY a.id DESC LIMIT ?",
        (limit,),
    )
