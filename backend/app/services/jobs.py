"""Background job manager for rendering.

Long work runs in a worker thread (never in the request), writes progress into
`render_jobs`, and survives navigation in the UI. One render per project at a
time; a second request returns the running job instead of starting another.
"""
from __future__ import annotations

import json
import threading
import traceback
from pathlib import Path
from typing import Any

from ..core.config import LOGS_DIR, ensure_dirs
from ..core.db import execute, log_activity, query_all, query_one, utcnow
from ..core.logging import get_logger
from ..video_engine import renderer

log = get_logger(__name__)

_LOCK = threading.Lock()
_RUNNING: dict[int, int] = {}  # project_id -> job_id


def _now() -> str:
    return utcnow()


def create_job(project: dict[str, Any], options: dict[str, Any]) -> int:
    job_id = execute(
        "INSERT INTO render_jobs(project_id, status, stage, progress, message, resolution,"
        " aspect_ratio, created_at) VALUES(?,?,?,?,?,?,?,?)",
        (int(project["id"]), "queued", "queued", 0, "Queued",
         options.get("resolution") or project["resolution"],
         options.get("aspect_ratio") or project["aspect_ratio"], _now()),
    )
    return job_id


def update_job(job_id: int, **fields: Any) -> None:
    if not fields:
        return
    assignments = ", ".join(f"{k} = ?" for k in fields)
    execute(f"UPDATE render_jobs SET {assignments} WHERE id = ?", (*fields.values(), job_id))


def _run(job_id: int, project: dict[str, Any], options: dict[str, Any]) -> None:
    ensure_dirs()
    log_path = LOGS_DIR / f"render_{job_id:05d}.log"
    project_id = int(project["id"])

    def progress(stage: str, pct: int, message: str) -> None:
        update_job(job_id, stage=stage, progress=int(pct), message=message[:240])
        try:
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(f"{utcnow()} | {stage} | {pct}% | {message}\n")
        except OSError:
            pass

    update_job(job_id, status="running", started_at=_now(), stage="prepare", progress=1,
               message="Starting render…", log_path=str(log_path))
    execute("UPDATE projects SET status = 'rendering', updated_at = ? WHERE id = ?",
            (_now(), project_id))

    try:
        result = renderer.render_project(project, job_id, options, progress)
        total = result["duration"]
        validation = result.get("validation") or {}
        scene_states = result.get("scene_states") or {}
        update_job(
            job_id, status="completed", stage="done", progress=100,
            message="Render complete and validated", output_path=result["path"],
            finished_at=_now(), total_duration=total, error=None,
            validation=json.dumps(validation, ensure_ascii=False),
            scene_states=json.dumps(scene_states, ensure_ascii=False),
        )
        execute(
            "INSERT INTO exports(project_id, job_id, path, size_bytes, duration_sec, width, height,"
            " validation, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (project_id, job_id, result["path"], result["size_bytes"], result["duration"],
             result["width"], result["height"],
             json.dumps(validation, ensure_ascii=False), _now()),
        )
        execute(
            "UPDATE projects SET status = 'rendered', progress = 100, final_video_path = ?,"
            " updated_at = ? WHERE id = ?",
            (result["path"], _now(), project_id),
        )
        log_activity(
            f"Documentary rendered - {result['duration'] / 60:.1f} min, "
            f"{result['size_bytes'] / 1048576:.1f} MB",
            "render", project_id,
        )
        log.info("Render job %s complete: %s", job_id, result["path"])
    except Exception as exc:  # noqa: BLE001 - surfaced to the UI
        detail = str(exc)
        extra = getattr(exc, "details", None)
        if extra:
            detail = detail + "\n" + "\n".join(str(item) for item in extra)
        log.error("Render job %s failed: %s\n%s", job_id, exc, traceback.format_exc())
        update_job(
            job_id, status="failed", stage="failed", progress=0, message="Render failed",
            error=detail[:4000], finished_at=_now(),
        )
        # A failed retry must not erase a film that already rendered: keep the
        # project "rendered" while the newer job keeps its own failure record.
        previous = query_one(
            "SELECT path FROM exports WHERE project_id = ? ORDER BY id DESC LIMIT 1",
            (project_id,),
        )
        if previous and previous.get("path") and Path(previous["path"]).exists():
            execute("UPDATE projects SET status = 'rendered', updated_at = ? WHERE id = ?",
                    (_now(), project_id))
            log_activity(
                f"Render failed, previous export kept: {detail[:150]}", "error", project_id
            )
        else:
            execute("UPDATE projects SET status = 'failed', updated_at = ? WHERE id = ?",
                    (_now(), project_id))
            log_activity(f"Render failed: {detail[:180]}", "error", project_id)
        try:
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(f"\nFAILED: {detail}\n{traceback.format_exc()}\n")
        except OSError:
            pass
    finally:
        with _LOCK:
            _RUNNING.pop(project_id, None)


def start_render(project: dict[str, Any], options: dict[str, Any]) -> dict[str, Any]:
    project_id = int(project["id"])
    with _LOCK:
        running_id = _RUNNING.get(project_id)
        if running_id:
            return {"job_id": running_id, "already_running": True}
        job_id = create_job(project, options)
        _RUNNING[project_id] = job_id

    thread = threading.Thread(
        target=_run, args=(job_id, project, options), name=f"render-{job_id}", daemon=True
    )
    thread.start()
    log_activity("Render queued", "render", project_id)
    return {"job_id": job_id, "already_running": False}


def get_job(job_id: int) -> dict[str, Any] | None:
    job = query_one("SELECT * FROM render_jobs WHERE id = ?", (job_id,))
    if not job:
        return None
    job["is_active"] = job["status"] in ("queued", "running")
    return job


def project_jobs(project_id: int, limit: int = 20) -> list[dict[str, Any]]:
    return query_all(
        "SELECT * FROM render_jobs WHERE project_id = ? ORDER BY id DESC LIMIT ?",
        (project_id, limit),
    )


def latest_job(project_id: int) -> dict[str, Any] | None:
    return query_one(
        "SELECT * FROM render_jobs WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project_id,)
    )


def job_log(job_id: int, lines: int = 120) -> str:
    job = get_job(job_id)
    if not job or not job.get("log_path"):
        return ""
    path = Path(job["log_path"])
    if not path.exists():
        return ""
    content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(content[-lines:])


def is_rendering(project_id: int) -> bool:
    with _LOCK:
        return project_id in _RUNNING
