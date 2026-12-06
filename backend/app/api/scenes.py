"""Scene Planner endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..ai_engine import script_engine
from ..core.db import execute, query_one, utcnow
from ..core.files import enrich_many
from ..schemas import (
    RegenerateSceneRequest,
    SceneCreate,
    SceneReorder,
    SceneUpdate,
)
from ..services import scene_engine
from .deps import get_project, get_scene

router = APIRouter(prefix="/api/scenes", tags=["scenes"])


def _attach_urls(scenes: list[dict]) -> list[dict]:
    return enrich_many(scenes, "image_path", "voice_path")


@router.post("/generate")
def generate_scenes(project_id: int) -> dict:
    """Convert the saved script into editable scenes (replaces the current plan)."""
    project = get_project(project_id)
    script = query_one(
        "SELECT * FROM scripts WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project_id,)
    )
    if not script:
        raise HTTPException(status_code=400, detail="Generate or write a script first.")

    parsed = script_engine.parse_script_text(script["content"])
    if not parsed:
        raise HTTPException(
            status_code=400,
            detail="The script has no [SCENE n] blocks. Use 'Generate script' to rebuild the format.",
        )
    scenes = scene_engine.replace_scenes(project_id, parsed, project["language"])
    return {"scenes": _attach_urls(scenes), "count": len(scenes)}


@router.get("/{project_id}")
def list_scenes(project_id: int) -> dict:
    get_project(project_id)
    scenes = _attach_urls(scene_engine.list_scenes(project_id))
    return {
        "scenes": scenes,
        "stats": scene_engine.timeline_stats(project_id),
    }


@router.post("", status_code=201)
def create_scene(payload: SceneCreate, project_id: int) -> dict:
    project = get_project(project_id)
    scenes = scene_engine.add_scene(project_id, payload.model_dump(), project["language"])
    return {"scenes": _attach_urls(scenes)}


@router.put("/{scene_id}")
def update_scene(scene_id: int, payload: SceneUpdate) -> dict:
    scene = get_scene(scene_id)
    updated = scene_engine.update_scene(scene_id, payload.model_dump(exclude_none=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Scene not found")
    return {
        "scene": updated,
        "scenes": _attach_urls(scene_engine.list_scenes(int(scene["project_id"]))),
    }


@router.delete("/{scene_id}")
def delete_scene(scene_id: int) -> dict:
    project_id = scene_engine.delete_scene(scene_id)
    if project_id is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    return {"ok": True, "scenes": _attach_urls(scene_engine.list_scenes(project_id))}


@router.post("/reorder")
def reorder_scenes(payload: SceneReorder, project_id: int) -> dict:
    get_project(project_id)
    scenes = scene_engine.reorder(project_id, payload.scene_ids)
    return {"scenes": _attach_urls(scenes)}


@router.post("/{scene_id}/rewrite")
def rewrite_scene_narration(scene_id: int, payload: RegenerateSceneRequest) -> dict:
    """Rewrite / expand / shorten a scene's narration in place."""
    scene = get_scene(scene_id)
    project = get_project(int(scene["project_id"]))
    new_narration = script_engine.rewrite_scene(
        project, scene["narration"], payload.instruction
    )
    execute(
        "UPDATE scenes SET narration = ?, updated_at = ? WHERE id = ?",
        (new_narration, utcnow(), scene_id),
    )
    scene_engine.reindex(int(project["id"]))
    return {
        "narration": new_narration,
        "scenes": _attach_urls(scene_engine.list_scenes(int(project["id"]))),
    }


@router.get("/{project_id}/timeline")
def timeline(project_id: int) -> dict:
    get_project(project_id)
    scenes = scene_engine.list_scenes(project_id)
    return {
        "scenes": _attach_urls(scenes),
        "stats": scene_engine.timeline_stats(project_id),
        "total_duration": sum(float(s["duration_sec"] or 0) for s in scenes),
    }
