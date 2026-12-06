"""Scene planner: keeps the scene timeline consistent and editable.

Scenes are stored with real durations. `reindex` recomputes scene numbers and
start/end times so the timeline always matches what the renderer will produce.
"""
from __future__ import annotations

import json
from typing import Any

from ..core.db import execute, execute_rowcount, log_activity, query_all, query_one, utcnow
from ..core.logging import get_logger
from ..core.utils import clamp, estimate_caption_duration, word_count

log = get_logger(__name__)


def list_scenes(project_id: int) -> list[dict[str, Any]]:
    rows = query_all(
        "SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no, id", (project_id,)
    )
    for row in rows:
        try:
            row["source_refs"] = json.loads(row.get("source_refs") or "[]")
        except json.JSONDecodeError:
            row["source_refs"] = []
    return rows


def reindex(project_id: int) -> list[dict[str, Any]]:
    """Renumber scenes 1..n and recompute start/end from durations."""
    scenes = query_all(
        "SELECT id, duration_sec, voice_duration FROM scenes WHERE project_id = ? ORDER BY scene_no, id",
        (project_id,),
    )
    now = utcnow()
    cursor = 0.0
    for index, scene in enumerate(scenes, start=1):
        duration = float(scene.get("voice_duration") or scene.get("duration_sec") or 5.0)
        duration = max(1.0, duration)
        execute(
            "UPDATE scenes SET scene_no = ?, start_sec = ?, end_sec = ?, updated_at = ? WHERE id = ?",
            (index, round(cursor, 3), round(cursor + duration, 3), now, scene["id"]),
        )
        cursor += duration
    return list_scenes(project_id)


def replace_scenes(project_id: int, scenes: list[dict[str, Any]], language: str = "en") -> list[dict[str, Any]]:
    """Replace every scene for a project (used by 'generate scenes')."""
    execute("DELETE FROM scenes WHERE project_id = ?", (project_id,))
    now = utcnow()
    cursor = 0.0
    for index, scene in enumerate(scenes, start=1):
        narration = (scene.get("narration") or "").strip()
        duration = float(scene.get("duration_sec") or 0) or max(
            3.0, estimate_caption_duration(narration, language)
        )
        duration = clamp(duration, 1.0, 600.0)
        refs = json.dumps(scene.get("source_refs") or [], ensure_ascii=False)
        execute(
            "INSERT INTO scenes(project_id, scene_no, title, narration, visual_prompt, music_mood,"
            " transition, duration_sec, start_sec, end_sec, source_refs, ken_burns, created_at, updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                project_id, index, (scene.get("title") or f"Scene {index}")[:200], narration,
                scene.get("visual_prompt") or "", scene.get("music_mood") or "dramatic",
                scene.get("transition") or "fade", round(duration, 3),
                round(cursor, 3), round(cursor + duration, 3), refs,
                scene.get("ken_burns") or "in", now, now,
            ),
        )
        cursor += duration
    execute(
        "UPDATE projects SET status = CASE WHEN status IN ('draft','researched','scripted')"
        " THEN 'scenes_ready' ELSE status END, updated_at = ? WHERE id = ?",
        (now, project_id),
    )
    log_activity(f"{len(scenes)} scenes planned", "scenes", project_id)
    return list_scenes(project_id)


def add_scene(project_id: int, data: dict[str, Any], language: str = "en") -> list[dict[str, Any]]:
    narration = (data.get("narration") or "").strip()
    duration = float(data.get("duration_sec") or 0) or max(
        3.0, estimate_caption_duration(narration, language)
    )
    max_no = query_one(
        "SELECT COALESCE(MAX(scene_no), 0) AS m FROM scenes WHERE project_id = ?", (project_id,)
    )
    now = utcnow()
    execute(
        "INSERT INTO scenes(project_id, scene_no, title, narration, visual_prompt, music_mood,"
        " transition, duration_sec, start_sec, end_sec, created_at, updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            project_id, int((max_no or {}).get("m", 0)) + 1, (data.get("title") or "New scene")[:200],
            narration, data.get("visual_prompt") or "", data.get("music_mood") or "dramatic",
            data.get("transition") or "fade", round(duration, 3), 0, 0, now, now,
        ),
    )
    log_activity("Scene added", "scenes", project_id)
    return reindex(project_id)


def update_scene(scene_id: int, data: dict[str, Any]) -> dict[str, Any] | None:
    scene = query_one("SELECT * FROM scenes WHERE id = ?", (scene_id,))
    if not scene:
        return None
    fields: dict[str, Any] = {}
    for key in ("title", "narration", "visual_prompt", "music_mood", "transition", "ken_burns"):
        if data.get(key) is not None:
            fields[key] = data[key]
    if data.get("duration_sec") is not None:
        fields["duration_sec"] = clamp(float(data["duration_sec"]), 1.0, 600.0)
    if "narration" in fields and "duration_sec" not in fields:
        # narration changed but no explicit duration: keep timing if audio exists
        pass

    if fields:
        fields["updated_at"] = utcnow()
        assignments = ", ".join(f"{k} = ?" for k in fields)
        execute(
            f"UPDATE scenes SET {assignments} WHERE id = ?",
            (*fields.values(), scene_id),
        )
    reindex(int(scene["project_id"]))
    return query_one("SELECT * FROM scenes WHERE id = ?", (scene_id,))


def delete_scene(scene_id: int) -> int | None:
    scene = query_one("SELECT project_id FROM scenes WHERE id = ?", (scene_id,))
    if not scene:
        return None
    execute("DELETE FROM scenes WHERE id = ?", (scene_id,))
    reindex(int(scene["project_id"]))
    log_activity("Scene deleted", "scenes", int(scene["project_id"]))
    return int(scene["project_id"])


def reorder(project_id: int, scene_ids: list[int]) -> list[dict[str, Any]]:
    now = utcnow()
    for index, scene_id in enumerate(scene_ids, start=1):
        execute(
            "UPDATE scenes SET scene_no = ?, updated_at = ? WHERE id = ? AND project_id = ?",
            (index, now, scene_id, project_id),
        )
    # any scene not in the list keeps a stable position after the listed ones
    remaining = query_all(
        "SELECT id FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,)
    )
    counter = len(scene_ids)
    for row in remaining:
        if row["id"] in scene_ids:
            continue
        counter += 1
        execute("UPDATE scenes SET scene_no = ? WHERE id = ?", (counter, row["id"]))
    return reindex(project_id)


def timeline_stats(project_id: int) -> dict[str, Any]:
    row = query_one(
        "SELECT COUNT(*) AS count, COALESCE(SUM(duration_sec),0) AS duration,"
        " SUM(CASE WHEN voice_path IS NOT NULL THEN 1 ELSE 0 END) AS voiced,"
        " SUM(CASE WHEN image_path IS NOT NULL THEN 1 ELSE 0 END) AS with_images"
        " FROM scenes WHERE project_id = ?",
        (project_id,),
    )
    return {
        "scene_count": int(row["count"] or 0) if row else 0,
        "total_duration": round(float(row["duration"] or 0), 2) if row else 0.0,
        "voiced_scenes": int(row["voiced"] or 0) if row else 0,
        "scenes_with_images": int(row["with_images"] or 0) if row else 0,
    }
