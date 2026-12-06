"""Thumbnail Studio endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..core.files import to_url
from ..schemas import ThumbnailRequest
from ..services import thumbnail_engine
from .deps import get_project

router = APIRouter(prefix="/api/thumbnail", tags=["thumbnail"])


@router.post("/generate")
def generate(payload: ThumbnailRequest, project_id: int) -> dict:
    project = get_project(project_id)
    try:
        result = thumbnail_engine.generate_thumbnail(project, payload.model_dump())
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Thumbnail generation failed: {exc}") from exc
    result["url"] = to_url(result["path"])
    result["png_url"] = to_url(result["png_path"])
    return result


@router.get("/{project_id}")
def read_thumbnail(project_id: int) -> dict:
    get_project(project_id)
    latest = thumbnail_engine.latest_thumbnail(project_id)
    history = thumbnail_engine.history(project_id)
    for item in history:
        item["url"] = to_url(item.get("path"))
        item["png_url"] = to_url(item.get("png_path"))
    if latest:
        latest["url"] = to_url(latest.get("path"))
        latest["png_url"] = to_url(latest.get("png_path"))
    return {"exists": bool(latest), "thumbnail": latest, "history": history}
