"""Compatibility wrapper around :mod:`app.services.blender_engine`.

This module used to contain a hand-built bpy script and a simulated loading
state. Neither was valid: the generated script called APIs that do not exist in
Blender (`obj.select_all`, `primitive_capsule_add`, `mat.node_nodes`) and
referenced host-side variables from inside the script, and the loading globals
were never read by any caller. Both have been removed.

Use :mod:`app.services.blender_engine` directly in new code. The two names kept
here exist only so older imports keep resolving.
"""
from __future__ import annotations

from typing import Any

from .core.timeline import scene_duration
from .services import blender_engine
from .services.visual_engine import output_size

__all__ = ["blender_render_scene", "blender_status", "build_blender_script"]


def blender_status() -> dict[str, Any]:
    return blender_engine.status()


def build_blender_script() -> str:
    """The exact bpy source that will be executed for a scene."""
    return blender_engine.build_script()


def blender_render_scene(
    project: dict[str, Any],
    scene: dict[str, Any],
    size: tuple[int, int] | None = None,
    fps: int = 24,
    duration: float | None = None,
    resolution: str | None = None,
    aspect_ratio: str | None = None,
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render one scene with Blender and return the engine's result dict.

    Returns ``{"ok", "path", "engine", "seconds", "error", "attempts"}``.
    ``ok`` is False (with a reason) when Blender is not installed; callers are
    expected to fall back to the FFmpeg clip in that case.
    """
    size = size or output_size(
        aspect_ratio or project.get("aspect_ratio") or "16:9",
        resolution or project.get("resolution") or "720p",
    )
    if duration is None:
        duration = scene_duration(scene)
    return blender_engine.render_scene(project, scene, size, fps, float(duration), options)
