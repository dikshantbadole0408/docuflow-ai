"""Video render + exports endpoints."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..core.config import FFMPEG_BIN, FFPROBE_BIN, STORAGE_DIR
from ..core.db import get_setting, query_all, query_one
from ..core.files import enrich, enrich_many, to_url
from ..core.timeline import build_plan, DEFAULT_FPS, format_timeline
from ..schemas import RenderRequest
from ..services import jobs
from ..video_engine import ffmpeg_utils, validate
from .deps import get_project

router = APIRouter(tags=["render"])


@router.post("/api/video/render")
def start_render(payload: RenderRequest, project_id: int) -> dict:
    project = get_project(project_id)
    if not FFMPEG_BIN or not FFPROBE_BIN:
        raise HTTPException(
            status_code=400,
            detail="FFmpeg is not installed or not on PATH. Install it and restart the backend.",
        )
    if jobs.is_rendering(project_id):
        latest = jobs.latest_job(project_id)
        return {"job_id": latest["id"] if latest else None, "already_running": True}

    options = payload.model_dump()
    result = jobs.start_render(project, options)
    return {
        **result,
        "message": "Render started. Progress is streamed from FFmpeg.",
    }


@router.get("/api/render/status/{project_id}")
def project_render_status(project_id: int) -> dict:
    get_project(project_id)
    job = jobs.latest_job(project_id)
    if job:
        enrich(job, "output_path")
    return {"job": job, "rendering": jobs.is_rendering(project_id), "jobs": jobs.project_jobs(project_id)}


@router.get("/api/render/{job_id}/status")
def render_status(job_id: int) -> dict:
    job = jobs.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Render job not found")
    enrich(job, "output_path")
    job["output_url"] = to_url(job.get("output_path"))
    return job


@router.get("/api/render/{job_id}/log")
def render_log(job_id: int) -> dict:
    job = jobs.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Render job not found")
    return {"job_id": job_id, "log": jobs.job_log(job_id)}


@router.get("/api/exports")
def list_exports(limit: int = 50) -> list[dict]:
    rows = query_all(
        "SELECT e.*, p.title AS project_title, p.language FROM exports e"
        " JOIN projects p ON p.id = e.project_id ORDER BY e.id DESC LIMIT ?",
        (limit,),
    )
    for row in rows:
        row["url"] = to_url(row["path"])
        row["exists"] = Path(row["path"]).exists()
    return rows


@router.get("/api/exports/{project_id}")
def project_exports(project_id: int) -> list[dict]:
    get_project(project_id)
    rows = query_all(
        "SELECT * FROM exports WHERE project_id = ? ORDER BY id DESC", (project_id,)
    )
    for row in rows:
        row["url"] = to_url(row["path"])
        row["exists"] = Path(row["path"]).exists()
    return enrich_many(rows, "path")


@router.get("/api/exports/download/{export_id}")
def download_export(export_id: int) -> FileResponse:
    row = query_one(
        "SELECT e.*, p.title FROM exports e JOIN projects p ON p.id = e.project_id WHERE e.id = ?",
        (export_id,),
    )
    if not row or not Path(row["path"]).exists():
        raise HTTPException(status_code=404, detail="Export file not found")
    safe_title = "".join(c for c in row["title"] if c.isalnum() or c in " -_")[:50].strip() or "documentary"
    return FileResponse(row["path"], filename=f"{safe_title}.mp4", media_type="video/mp4")


@router.delete("/api/exports/{export_id}")
def delete_export(export_id: int) -> dict:
    row = query_one("SELECT * FROM exports WHERE id = ?", (export_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Export not found")
    Path(row["path"]).unlink(missing_ok=True)
    from ..core.db import execute

    execute("DELETE FROM exports WHERE id = ?", (export_id,))
    return {"ok": True}


class RetryRequest(BaseModel):
    scene_no: int | None = Field(default=None, ge=1, le=500)


@router.post("/api/render/{job_id}/retry")
def retry_render(job_id: int, payload: RetryRequest | None = None) -> dict:
    """Re-run a failed/interrupted render, optionally re-doing one scene first.

    Successful scenes are cached, so a retry resumes instead of starting over.
    """
    job = jobs.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Render job not found")
    project = get_project(int(job["project_id"]))
    if jobs.is_rendering(int(project["id"])):
        latest = jobs.latest_job(int(project["id"]))
        return {"job_id": latest["id"] if latest else None, "already_running": True}

    try:
        options = json.loads(job.get("options_json") or "{}")
    except json.JSONDecodeError:
        options = {}
    if payload and payload.scene_no:
        options["retry_scene"] = payload.scene_no
    result = jobs.start_render(project, options)
    return {**result, "resumed_from": job_id,
            "message": "Retry queued - cached scenes are reused"}


@router.get("/api/render/{job_id}/validate")
def validate_render(job_id: int) -> dict:
    """Validate the produced MP4 on demand (never trusts stored progress)."""
    job = jobs.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Render job not found")
    path = job.get("output_path")
    if not path or not Path(path).exists():
        raise HTTPException(status_code=400, detail="This job has no output file yet")
    expected = float(job.get("total_duration") or 0) or None
    report = validate.validate_mp4(path, expected_seconds=expected)
    from ..core.db import execute

    execute("UPDATE render_jobs SET validation = ? WHERE id = ?",
            (json.dumps(report, ensure_ascii=False), job_id))
    return {"job_id": job_id, "report": report}


@router.post("/api/render/{job_id}/open-folder")
def open_output_folder(job_id: int, request: Request) -> dict:
    """Open the export folder in the OS file manager (local installs only).

    This spawns a process on the host, so it is refused for any client that is
    not on the loopback interface. A desktop install still works; an API bound
    to 0.0.0.0 cannot be used to launch a file manager remotely.
    """
    client = request.client.host if request.client else ""
    if client not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(
            status_code=403,
            detail="Opening a folder is only allowed from this machine.",
        )
    job = jobs.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Render job not found")
    path = job.get("output_path")
    folder = Path(path).parent if path else STORAGE_DIR
    folder.mkdir(parents=True, exist_ok=True)
    try:
        if os.name == "nt":
            os.startfile(str(folder))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])
        opened = True
    except Exception:  # noqa: BLE001 - headless servers have no file manager
        opened = False
    return {"opened": opened, "path": str(folder)}


@router.get("/api/render/timeline/{project_id}")
def project_timeline(project_id: int) -> dict:
    """The exact segment plan the renderer will produce (editor timeline)."""
    project = get_project(project_id)
    scenes = query_all("SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,))
    include = bool(get_setting("add_intro_outro", True))
    segments, total = build_plan(scenes, include_intro=include, include_outro=include)
    rows = format_timeline(segments)
    for row, segment in zip(rows, segments):
        scene = segment.get("scene") or {}
        if scene:
            row["scene_id"] = scene.get("id")
            row["voice_seconds"] = round(float(scene.get("voice_duration") or 0), 2)
            row["voice_speed"] = float(scene.get("voice_speed") or 1.0)
            row["transition"] = scene.get("transition")
            row["image_url"] = to_url(scene.get("image_path"))
    return {"segments": rows, "total": total, "fps": int(get_setting("render_fps", DEFAULT_FPS))}


@router.get("/api/render/preflight/{project_id}")
def preflight(project_id: int) -> dict:
    """What is missing before a render can succeed (shown in the editor)."""
    project = get_project(project_id)
    scenes = query_all(
        "SELECT id, scene_no, voice_path, image_path, narration FROM scenes"
        " WHERE project_id = ? ORDER BY scene_no",
        (project_id,),
    )
    scenes_full = query_all("SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,))
    include = bool(get_setting("add_intro_outro", True))
    _segments, planned_total = build_plan(scenes_full, include_intro=include, include_outro=include)
    usage = shutil.disk_usage(STORAGE_DIR)
    # 720p H.264 at CRF 20 is roughly 1 MB per 8 seconds; keep a safety factor.
    needed = max(120 * 1024 * 1024, int(planned_total / 8 * 1024 * 1024 * 3))
    shots = query_one(
        "SELECT COUNT(*) AS c FROM scene_shots WHERE project_id = ?", (project_id,)
    )
    info = {
        "ffmpeg": bool(FFMPEG_BIN),
        "ffprobe": bool(FFPROBE_BIN),
        "scene_count": len(scenes),
        "fps": int(get_setting("render_fps", DEFAULT_FPS)),
        "planned_seconds": planned_total,
        "shot_count": int((shots or {}).get("c") or 0),
        "disk_free_bytes": usage.free,
        "disk_needed_bytes": needed,
        "disk_ok": usage.free > needed,
        "missing_voice": [
            s["scene_no"] for s in scenes
            if not s.get("voice_path") or not Path(s["voice_path"]).exists()
        ],
        "missing_image": [
            s["scene_no"] for s in scenes
            if not s.get("image_path") or not Path(s["image_path"]).exists()
        ],
        "resolution": project["resolution"],
        "aspect_ratio": project["aspect_ratio"],
        "can_render": bool(FFMPEG_BIN) and len(scenes) > 0,
        "note": "Missing narration or visuals are generated automatically when the render starts.",
    }
    if FFMPEG_BIN:
        try:
            info["ffmpeg_version"] = (ffmpeg_utils.probe.__module__ and None) or None
            import subprocess

            result = subprocess.run([FFMPEG_BIN, "-version"], capture_output=True, text=True, timeout=20)
            info["ffmpeg_version"] = result.stdout.splitlines()[0] if result.stdout else "unknown"
        except Exception:  # noqa: BLE001
            info["ffmpeg_version"] = "unknown"
    return info
