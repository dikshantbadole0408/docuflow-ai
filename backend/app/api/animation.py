"""Blender Animation Studio endpoints.

Every route here reports real state: the engine status comes from running
`blender --version`, a job only reaches 100% when Blender produced a file that
FFprobe can read, and missing Blender is reported instead of faked.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..core.config import project_dir
from ..core.db import get_setting, query_all
from ..core.files import to_url
from ..core.timeline import DEFAULT_FPS, scene_duration
from ..services import blender_engine
from ..services.visual_engine import output_size
from .deps import get_project, get_scene

router = APIRouter(prefix="/api/animation", tags=["animation"])


class BlendOptions(BaseModel):
    character: Literal["academic", "space", "historical", "scientific", "generic"] | None = None
    environment: Literal["academic", "space", "historical", "scientific", "generic"] | None = None
    camera: Literal["orbit", "push_in", "pull_out", "pan_left", "pan_right", "static"] | None = None
    samples: int = Field(default=24, ge=8, le=64)
    resolution_percentage: int = Field(default=100, ge=50, le=100)


def _size_and_fps(project: dict) -> tuple[tuple[int, int], int]:
    size = output_size(project.get("aspect_ratio") or "16:9", project.get("resolution") or "720p")
    fps = int(get_setting("render_fps", DEFAULT_FPS) or DEFAULT_FPS)
    return size, fps


@router.get("/status")
def engine_status() -> dict:
    report = blender_engine.status()
    return {
        **report,
        "characters": list(blender_engine.CHARACTERS),
        "environments": list(blender_engine.ENVIRONMENTS),
        "camera_moves": list(blender_engine.CAMERA_MOVES),
    }


@router.get("/project/{project_id}")
def project_animation(project_id: int) -> dict:
    project = get_project(project_id)
    scenes = query_all(
        "SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,)
    )
    clips = []
    for scene in scenes:
        path = scene.get("blender_clip_path")
        clips.append({
            "scene_id": scene["id"],
            "scene_no": scene["scene_no"],
            "title": scene.get("title"),
            "duration": scene_duration(scene),
            "engine": scene.get("render_engine") or "ffmpeg",
            "clip_path": path,
            "clip_url": to_url(path) if path else None,
            "options": scene.get("blender_options") or "{}",
        })
    return {
        "status": blender_engine.status(),
        "project": {
            "id": project["id"],
            "title": project["title"],
            "topic": project["topic"],
            "resolution": project["resolution"],
            "aspect_ratio": project["aspect_ratio"],
        },
        "clips": clips,
        "jobs": blender_engine.jobs_for_project(project_id),
    }


@router.post("/scene/{scene_id}")
def render_scene(scene_id: int, payload: BlendOptions | None = None) -> dict:
    scene = get_scene(scene_id)
    project = get_project(int(scene["project_id"]))
    size, fps = _size_and_fps(project)
    options = (payload or BlendOptions()).model_dump(exclude_none=True)
    result = blender_engine.start_scene(
        project, scene, size, fps, scene_duration(scene), options
    )
    if result.get("error"):
        raise HTTPException(status_code=503, detail=result["error"])
    return {**result, "scene_id": scene_id, "size": list(size), "fps": fps}


@router.post("/project/{project_id}")
def render_project(project_id: int, payload: BlendOptions | None = None) -> dict:
    project = get_project(project_id)
    scenes = query_all(
        "SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,)
    )
    if not scenes:
        raise HTTPException(status_code=400, detail="Plan the scenes before rendering animation.")
    size, fps = _size_and_fps(project)
    options = (payload or BlendOptions()).model_dump(exclude_none=True)
    durations = {int(scene["id"]): scene_duration(scene) for scene in scenes}
    result = blender_engine.start_project(project, scenes, size, fps, durations, options)
    if result.get("error"):
        raise HTTPException(status_code=503, detail=result["error"])
    return {**result, "scene_count": len(scenes), "size": list(size), "fps": fps}


@router.get("/job/{job_id}")
def job_status(job_id: int) -> dict:
    job = blender_engine.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Animation job not found")
    return job


@router.delete("/scene/{scene_id}")
def clear_scene_animation(scene_id: int) -> dict:
    get_scene(scene_id)
    return blender_engine.clear_clip(scene_id)


@router.get("/output-dir/{project_id}")
def output_directory(project_id: int) -> dict:
    get_project(project_id)
    directory = project_dir(project_id) / "video" / "blender"
    directory.mkdir(parents=True, exist_ok=True)
    return {"path": str(directory)}
