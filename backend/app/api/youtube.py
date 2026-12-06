"""YouTube connection + upload endpoints."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from ..core.db import query_one
from ..schemas import YouTubeUploadRequest
from ..youtube import client as yt
from .deps import get_project

router = APIRouter(prefix="/api/youtube", tags=["youtube"])


@router.get("/status")
def status() -> dict:
    return yt.status()


@router.post("/connect")
def connect() -> dict:
    try:
        return yt.authorization_url()
    except yt.YouTubeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/callback")
def callback(code: str | None = None, state: str | None = None,
             error: str | None = None) -> HTMLResponse:
    if error:
        return HTMLResponse(_page("Authorisation cancelled", f"Google returned: {error}", False), status_code=400)
    if not code or not state:
        return HTMLResponse(_page("Missing parameters", "The callback was called without a code.", False),
                            status_code=400)
    try:
        result = yt.complete_oauth(code, state)
    except Exception as exc:  # noqa: BLE001
        return HTMLResponse(_page("Connection failed", str(exc), False), status_code=400)
    return HTMLResponse(
        _page("Channel connected", f"{result['channel_title']} is now linked to DocuFlow AI.", True)
    )


@router.post("/disconnect")
def disconnect() -> dict:
    yt.disconnect()
    return {"ok": True}


@router.post("/upload")
def upload(payload: YouTubeUploadRequest, project_id: int) -> dict:
    project = get_project(project_id)
    if not payload.approved:
        raise HTTPException(
            status_code=400,
            detail="Upload requires explicit approval. Set approved=true after reviewing the video.",
        )

    video_path = project.get("final_video_path")
    if not video_path or not Path(video_path).exists():
        row = query_one(
            "SELECT path FROM exports WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project_id,)
        )
        video_path = row["path"] if row else None
    if not video_path or not Path(video_path).exists():
        raise HTTPException(status_code=400, detail="No rendered MP4 found. Render the documentary first.")

    if not yt.status()["connected"]:
        raise HTTPException(status_code=400, detail="Connect a YouTube channel first.")

    seo = query_one("SELECT * FROM seo_metadata WHERE project_id = ?", (project_id,)) or {}
    import json

    tags = payload.tags
    if tags is None and seo.get("tags"):
        try:
            tags = json.loads(seo["tags"])
        except json.JSONDecodeError:
            tags = []

    options = {
        "title": payload.title or seo.get("title") or project["title"],
        "description": payload.description or seo.get("description") or "",
        "tags": tags or [],
        "privacy": payload.privacy,
        "category_id": payload.category_id,
        "approved": True,
    }
    upload_id = yt.create_upload_record(project, options)
    try:
        result = yt.upload_video(project, Path(video_path), options, upload_id)
    except yt.YouTubeError as exc:
        from ..core.db import execute, utcnow

        execute("UPDATE youtube_uploads SET status='failed', message=?, updated_at=? WHERE id=?",
                (str(exc)[:500], utcnow(), upload_id))
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {**result, "upload_id": upload_id}


@router.get("/uploads/{project_id}")
def uploads(project_id: int) -> list[dict]:
    get_project(project_id)
    return yt.uploads(project_id)


def _page(title: str, message: str, ok: bool) -> str:
    color = "#4ade80" if ok else "#f87171"
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>DocuFlow AI - YouTube</title>
<style>
 body{{background:#080b14;color:#e5e9f0;font-family:ui-sans-serif,system-ui,sans-serif;
      display:flex;align-items:center;justify-content:center;height:100vh;margin:0}}
 .card{{background:#111726;border:1px solid #1f2937;border-radius:18px;padding:40px 48px;max-width:520px;text-align:center}}
 h1{{color:{color};font-size:20px;margin:0 0 12px}}
 p{{color:#9aa5b8;line-height:1.6;margin:0 0 24px}}
 a{{display:inline-block;background:#1d4ed8;color:#fff;text-decoration:none;padding:11px 22px;border-radius:10px;font-size:14px}}
</style></head>
<body><div class="card"><h1>{title}</h1><p>{message}</p>
<a href="/publishing">Return to DocuFlow AI</a></div></body></html>"""
