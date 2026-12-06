"""Subtitle endpoints: generate, read, edit, export."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from ..core.files import to_url
from ..schemas import SubtitleRequest, SubtitleUpdate
from ..services import subtitle_engine
from .deps import get_project

router = APIRouter(prefix="/api/subtitles", tags=["subtitles"])


@router.post("/generate")
def generate(payload: SubtitleRequest, project_id: int) -> dict:
    project = get_project(project_id)
    try:
        result = subtitle_engine.generate_subtitles(
            project, language=payload.language, font_size=payload.font_size,
            font_name=payload.font_name, highlight=payload.highlight_words,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Subtitle generation failed: {exc}") from exc
    result["srt_url"] = to_url(result["srt_path"])
    result["vtt_url"] = to_url(result["vtt_path"])
    return result


@router.get("/{project_id}")
def read_subtitles(project_id: int) -> dict:
    get_project(project_id)
    data = subtitle_engine.get_subtitles(project_id)
    for row in data["rows"]:
        row["url"] = to_url(row.get("path"))
    return data


@router.put("/{project_id}")
def update_subtitles(project_id: int, payload: SubtitleUpdate) -> dict:
    project = get_project(project_id)
    try:
        result = subtitle_engine.update_srt(project, payload.content)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {**result, "ok": True}


@router.get("/{project_id}/export")
def export(project_id: int, fmt: str = Query(default="srt", pattern="^(srt|vtt)$")) -> FileResponse:
    get_project(project_id)
    path = subtitle_engine.export_path(project_id, fmt)
    if not path or not Path(path).exists():
        raise HTTPException(status_code=404, detail=f"No {fmt.upper()} subtitles generated yet.")
    media = "application/x-subrip" if fmt == "srt" else "text/vtt"
    return FileResponse(path, filename=f"subtitles_{project_id}.{fmt}", media_type=media)
