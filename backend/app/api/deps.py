"""Shared API helpers."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from ..core.db import query_one


def get_project(project_id: int) -> dict[str, Any]:
    project = query_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(status_code=404, detail=f"Project {project_id} not found")
    return project


def get_scene(scene_id: int) -> dict[str, Any]:
    scene = query_one("SELECT * FROM scenes WHERE id = ?", (scene_id,))
    if not scene:
        raise HTTPException(status_code=404, detail=f"Scene {scene_id} not found")
    return scene
