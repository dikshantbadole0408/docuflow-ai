"""Visual library + media import + music endpoints."""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..core.config import TEMP_DIR, ensure_dirs
from ..core.db import query_all
from ..core.files import to_url
from ..core.logging import get_logger
from ..core.security import ValidationError, safe_filename, validate_upload
from ..schemas import MusicRequest, VisualRequest
from ..services import music_engine, visual_engine
from .deps import get_project

log = get_logger(__name__)
router = APIRouter(prefix="/api/media", tags=["media"])


def _store_upload(file: UploadFile, kinds: set[str]) -> Path:
    ensure_dirs()
    suffix = Path(file.filename or "").suffix.lower()
    temp_name = TEMP_DIR / f"upload_{uuid.uuid4().hex}{suffix}"
    size = 0
    with temp_name.open("wb") as out:
        while chunk := file.file.read(1024 * 1024):
            size += len(chunk)
            if size > 300 * 1024 * 1024:
                out.close()
                temp_name.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail="File exceeds the 300 MB limit.")
            out.write(chunk)
    try:
        validate_upload(file.filename or "", size, kinds=kinds)
    except ValidationError as exc:
        temp_name.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return temp_name


@router.get("/library")
def media_library(
    project_id: int | None = None,
    kind: str | None = None,
    limit: int = 200,
) -> dict:
    """Every visual asset already on this machine, newest first.

    Read-only and completely offline: it lists ``media_assets`` rows whose file
    still exists, so the visual library never waits for a stock provider and
    never shows an asset that has been deleted from disk.
    """
    limit = max(1, min(int(limit or 200), 500))
    sql = "SELECT * FROM media_assets WHERE 1=1"
    params: list[object] = []
    if project_id:
        get_project(project_id)
        sql += " AND project_id = ?"
        params.append(project_id)
    if kind:
        sql += " AND kind = ?"
        params.append(kind)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    items: list[dict] = []
    for row in query_all(sql, tuple(params)):
        path = Path(row["path"]) if row.get("path") else None
        if path is None or not path.exists():
            continue
        row["url"] = to_url(path)
        row["size_bytes"] = path.stat().st_size
        items.append(row)
    return {
        "items": items,
        "count": len(items),
        "kinds": sorted({item["kind"] for item in items}),
    }


@router.get("/visuals/{project_id}")
def visuals(project_id: int) -> dict:
    get_project(project_id)
    data = visual_engine.visual_summary(project_id)
    for scene in data["scenes"]:
        scene["image_url"] = to_url(scene.get("image_path"))
    for asset in data["assets"]:
        asset["url"] = to_url(asset.get("path"))
    return data


@router.post("/visuals")
def assign_visuals(payload: VisualRequest, project_id: int) -> dict:
    project = get_project(project_id)
    try:
        result = visual_engine.assign_visuals(
            project, payload.scene_ids, strategy=payload.strategy, force=payload.force
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Visual assignment failed: {exc}") from exc
    for scene in result["scenes"]:
        scene["image_url"] = to_url(scene.get("image_path"))
    return result


@router.post("/import")
async def import_media(project_id: int = Form(...), scene_id: int | None = Form(None),
                       kind: str = Form("image"), file: UploadFile = File(...)) -> dict:
    project = get_project(project_id)
    if kind not in ("image", "video", "music"):
        raise HTTPException(status_code=400, detail="kind must be image, video or music")

    temp_path = _store_upload(file, {"image"} if kind == "image" else {"video"} if kind == "video" else {"audio", "video"})
    display_name = safe_filename(file.filename or "upload")
    try:
        if kind == "image":
            result = visual_engine.import_image(project, scene_id, temp_path, display_name)
        elif kind == "video":
            result = visual_engine.import_video(project, scene_id, temp_path, display_name)
        else:
            result = music_engine.import_music(project, "custom", temp_path, display_name)
    finally:
        temp_path.unlink(missing_ok=True)

    result["url"] = to_url(result.get("path"))
    return result


@router.post("/scene-image")
async def set_scene_image(project_id: int = Form(...), scene_id: int = Form(...),
                          file: UploadFile = File(...)) -> dict:
    project = get_project(project_id)
    temp_path = _store_upload(file, {"image"})
    try:
        result = visual_engine.import_image(project, scene_id, temp_path,
                                            safe_filename(file.filename or "upload"))
    finally:
        temp_path.unlink(missing_ok=True)
    result["url"] = to_url(result.get("path"))
    return result


@router.get("/shots/{project_id}")
def shots(project_id: int) -> dict:
    """Every shot of every scene (what the renderer will actually show)."""
    from ..core.db import query_all

    get_project(project_id)
    rows = query_all(
        "SELECT s.*, sc.title AS scene_title, sc.scene_no FROM scene_shots s"
        " JOIN scenes sc ON sc.id = s.scene_id WHERE s.project_id = ?"
        " ORDER BY sc.scene_no, s.shot_no",
        (project_id,),
    )
    for row in rows:
        row["url"] = to_url(row.get("path"))
    return {"shots": rows, "count": len(rows),
            "providers": __import__(
                "app.services.visual_providers", fromlist=["provider_status"]
            ).provider_status()}


class LookRequest(BaseModel):
    motion: str | None = None
    effects: list[str] | None = None
    transition: str | None = None


@router.put("/scene/{scene_id}/look")
def set_look(scene_id: int, payload: LookRequest) -> dict:
    """Change camera motion / atmosphere / transition for a scene."""
    from ..services import visual_engine

    if payload.motion:
        from ..video_engine.motion import MOTIONS

        if payload.motion not in MOTIONS:
            raise HTTPException(status_code=400, detail=f"Unknown motion: {payload.motion}")
    try:
        scene = visual_engine.set_scene_look(
            scene_id, motion=payload.motion, effects=payload.effects,
            transition=payload.transition,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"scene": scene}


@router.get("/music/library")
def music_library() -> dict:
    items = music_engine.library()
    for item in items:
        item["url"] = to_url(item.get("path"))
    return {"items": items, "recipes": music_engine.RECIPES}


@router.post("/music")
def prepare_music(payload: MusicRequest, project_id: int) -> dict:
    project = get_project(project_id)
    try:
        result = music_engine.assign_music(project, payload.mood)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Music preparation failed: {exc}") from exc
    for item in result["moods"]:
        item["url"] = to_url(item.get("path"))
    return result


@router.get("/music/{project_id}")
def project_music(project_id: int) -> list[dict]:
    get_project(project_id)
    rows = music_engine.project_music(project_id)
    for row in rows:
        row["url"] = to_url(row.get("path"))
    return rows


@router.get("/audio/{project_id}")
def scene_audio(project_id: int) -> list[dict]:
    """All generated voice files for a project (used by scene previews)."""
    from ..core.db import query_all

    get_project(project_id)
    rows = query_all(
        "SELECT id, scene_no, voice_path, image_path FROM scenes WHERE project_id = ?"
        " ORDER BY scene_no",
        (project_id,),
    )
    for row in rows:
        row["voice_url"] = to_url(row.get("voice_path"))
        row["image_url"] = to_url(row.get("image_path"))
    return rows


@router.get("/download")
def download_asset(path: str) -> FileResponse:
    """Download a single generated asset (validated to stay inside storage)."""
    from ..core.config import STORAGE_DIR
    from ..core.security import safe_join

    try:
        target = safe_join(STORAGE_DIR, path)
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    media_type = "application/octet-stream"
    suffix = target.suffix.lower()
    if suffix in (".jpg", ".jpeg"):
        media_type = "image/jpeg"
    elif suffix == ".png":
        media_type = "image/png"
    elif suffix == ".mp3":
        media_type = "audio/mpeg"
    elif suffix == ".mp4":
        media_type = "video/mp4"
    return FileResponse(target, filename=target.name, media_type=media_type)
