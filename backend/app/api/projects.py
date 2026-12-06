"""Project CRUD, duplication and the per-project pipeline overview."""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from ..core.db import execute, log_activity, query_all, query_one, utcnow
from ..core.files import enrich, enrich_many
from ..schemas import DuplicateRequest, ProjectCreate, ProjectUpdate
from ..services import scene_engine, storage_service
from .deps import get_project

router = APIRouter(prefix="/api/projects", tags=["projects"])

PATH_FIELDS = ("final_video_path", "thumbnail_path")


@router.get("")
def list_projects(status: str | None = None, search: str | None = None,
                  limit: int = Query(default=200, ge=1, le=500)) -> dict[str, Any]:
    sql = "SELECT * FROM projects WHERE 1=1"
    params: list[Any] = []
    if status:
        sql += " AND status = ?"
        params.append(status)
    if search:
        sql += " AND (title LIKE ? OR topic LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    sql += " ORDER BY updated_at DESC, id DESC LIMIT ?"
    params.append(limit)
    projects = enrich_many(query_all(sql, params), *PATH_FIELDS)

    counts = query_one(
        "SELECT COUNT(*) AS total,"
        " SUM(CASE WHEN status IN ('rendered','published') THEN 1 ELSE 0 END) AS completed,"
        " SUM(CASE WHEN status NOT IN ('rendered','published') THEN 1 ELSE 0 END) AS pending"
        " FROM projects"
    )
    return {"items": projects, "counts": counts or {"total": 0, "completed": 0, "pending": 0}}


@router.post("", status_code=201)
def create_project(payload: ProjectCreate) -> dict[str, Any]:
    now = utcnow()
    project_id = execute(
        "INSERT INTO projects(title, topic, language, duration_minutes, category, target_audience,"
        " tone, narration_style, script_complexity, visual_style, aspect_ratio, resolution, voice,"
        " status, progress, created_at, updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            payload.title.strip(), payload.topic.strip(), payload.language, payload.duration_minutes,
            payload.category, payload.target_audience, payload.tone, payload.narration_style,
            payload.script_complexity, payload.visual_style, payload.aspect_ratio, payload.resolution,
            payload.voice, "draft", 0, now, now,
        ),
    )
    log_activity(f"Project created: '{payload.title}'", "project", project_id)
    return enrich(get_project(project_id), *PATH_FIELDS) or {}


@router.get("/{project_id}")
def read_project(project_id: int) -> dict[str, Any]:
    return enrich(get_project(project_id), *PATH_FIELDS) or {}


@router.put("/{project_id}")
def update_project(project_id: int, payload: ProjectUpdate) -> dict[str, Any]:
    get_project(project_id)
    data = {k: v for k, v in payload.model_dump(exclude_none=True).items()}
    if not data:
        return enrich(get_project(project_id), *PATH_FIELDS) or {}
    data["updated_at"] = utcnow()
    assignments = ", ".join(f"{k} = ?" for k in data)
    execute(f"UPDATE projects SET {assignments} WHERE id = ?", (*data.values(), project_id))
    log_activity("Project details updated", "project", project_id)
    return enrich(get_project(project_id), *PATH_FIELDS) or {}


@router.delete("/{project_id}")
def delete_project(project_id: int, delete_files: bool = True) -> dict[str, Any]:
    project = get_project(project_id)
    if delete_files:
        try:
            storage_service.delete_project_files(project_id)
        except Exception:  # noqa: BLE001 - metadata deletion still proceeds
            pass
    execute("DELETE FROM projects WHERE id = ?", (project_id,))
    log_activity(f"Project deleted: '{project['title']}'", "project")
    return {"ok": True, "deleted": project_id}


@router.post("/{project_id}/duplicate", status_code=201)
def duplicate_project(project_id: int, payload: DuplicateRequest | None = None) -> dict[str, Any]:
    source = get_project(project_id)
    now = utcnow()
    title = (payload.title if payload and payload.title else f"{source['title']} (copy)")[:160]
    new_id = execute(
        "INSERT INTO projects(title, topic, language, duration_minutes, category, target_audience,"
        " tone, narration_style, script_complexity, visual_style, aspect_ratio, resolution, voice,"
        " status, progress, created_at, updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            title, source["topic"], source["language"], source["duration_minutes"], source["category"],
            source["target_audience"], source["tone"], source["narration_style"],
            source["script_complexity"], source["visual_style"], source["aspect_ratio"],
            source["resolution"], source.get("voice"), "draft", 0, now, now,
        ),
    )

    script = query_one(
        "SELECT * FROM scripts WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project_id,)
    )
    if script:
        execute(
            "INSERT INTO scripts(project_id, language, content, word_count, estimated_seconds,"
            " provider, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?)",
            (new_id, script["language"], script["content"], script["word_count"],
             script["estimated_seconds"], script["provider"], now, now),
        )

    for scene in query_all(
        "SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,)
    ):
        execute(
            "INSERT INTO scenes(project_id, scene_no, title, narration, visual_prompt, music_mood,"
            " transition, duration_sec, start_sec, end_sec, source_refs, ken_burns, created_at, updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (new_id, scene["scene_no"], scene["title"], scene["narration"],
             scene["visual_prompt"], scene["music_mood"], scene["transition"],
             scene["duration_sec"], scene["start_sec"], scene["end_sec"],
             scene.get("source_refs") or "[]", scene.get("ken_burns") or "in", now, now),
        )

    for note in query_all("SELECT * FROM research_notes WHERE project_id = ?", (project_id,)):
        execute(
            "INSERT INTO research_notes(project_id, kind, heading, body, confidence, created_at)"
            " VALUES(?,?,?,?,?,?)",
            (new_id, note["kind"], note["heading"], note["body"], note["confidence"], now),
        )
    for src in query_all("SELECT * FROM research_sources WHERE project_id = ?", (project_id,)):
        execute(
            "INSERT INTO research_sources(project_id, title, url, publisher, license_note, accessed_at)"
            " VALUES(?,?,?,?,?,?)",
            (new_id, src["title"], src["url"], src["publisher"], src["license_note"], now),
        )

    log_activity(f"Project duplicated: '{title}'", "project", new_id)
    return enrich(get_project(new_id), *PATH_FIELDS) or {}


@router.get("/{project_id}/overview")
def project_overview(project_id: int) -> dict[str, Any]:
    project = get_project(project_id)

    research = query_one(
        "SELECT COUNT(*) AS notes, (SELECT COUNT(*) FROM research_sources WHERE project_id = ?) AS sources"
        " FROM research_notes WHERE project_id = ?",
        (project_id, project_id),
    ) or {"notes": 0, "sources": 0}
    script = query_one(
        "SELECT word_count, estimated_seconds, provider FROM scripts WHERE project_id = ?"
        " ORDER BY id DESC LIMIT 1",
        (project_id,),
    )
    stats = scene_engine.timeline_stats(project_id)
    subs = query_one(
        "SELECT COUNT(*) AS c FROM subtitles WHERE project_id = ? AND format = 'srt'", (project_id,)
    ) or {"c": 0}
    seo = query_one("SELECT title FROM seo_metadata WHERE project_id = ?", (project_id,))
    thumb = query_one(
        "SELECT path FROM thumbnails WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project_id,)
    )
    job = query_one(
        "SELECT * FROM render_jobs WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project_id,)
    )
    exports = query_all(
        "SELECT * FROM exports WHERE project_id = ? ORDER BY id DESC LIMIT 5", (project_id,)
    )
    sources = query_all(
        "SELECT title, url FROM research_sources WHERE project_id = ? LIMIT 5", (project_id,)
    )
    music = query_one(
        "SELECT COUNT(*) AS c FROM music_assets WHERE project_id = ?", (project_id,)
    ) or {"c": 0}

    steps = [
        {"key": "research", "label": "Research", "done": research["sources"] > 0,
         "detail": f"{research['sources']} sources, {research['notes']} notes"},
        {"key": "script", "label": "Script", "done": bool(script),
         "detail": f"{script['word_count']} words" if script else "Not generated"},
        {"key": "scenes", "label": "Scenes", "done": stats["scene_count"] > 0,
         "detail": f"{stats['scene_count']} scenes · {stats['total_duration'] / 60:.1f} min"},
        {"key": "voice", "label": "Narration", "done": stats["voiced_scenes"] > 0
         and stats["voiced_scenes"] == stats["scene_count"],
         "detail": f"{stats['voiced_scenes']}/{stats['scene_count']} scenes"},
        {"key": "visuals", "label": "Visuals", "done": stats["scenes_with_images"] > 0
         and stats["scenes_with_images"] == stats["scene_count"],
         "detail": f"{stats['scenes_with_images']}/{stats['scene_count']} scenes"},
        {"key": "subtitles", "label": "Subtitles", "done": subs["c"] > 0,
         "detail": "Generated" if subs["c"] else "Not generated"},
        {"key": "music", "label": "Music", "done": music["c"] > 0,
         "detail": f"{music['c']} track(s)"},
        {"key": "seo", "label": "SEO", "done": bool(seo), "detail": seo["title"] if seo else "Not generated"},
        {"key": "thumbnail", "label": "Thumbnail", "done": bool(thumb),
         "detail": "Ready" if thumb else "Not created"},
        {"key": "render", "label": "Final video", "done": bool(project.get("final_video_path")),
         "detail": job["status"] if job else "Not rendered"},
    ]
    next_step = next((s["key"] for s in steps if not s["done"]), "publish")

    return {
        "project": enrich(project, *PATH_FIELDS),
        "steps": steps,
        "next_step": next_step,
        "research": research,
        "script": script,
        "scene_stats": stats,
        "sources": sources,
        "render_job": job,
        "exports": enrich_many(exports, "path"),
        "has_subtitles": subs["c"] > 0,
        "has_seo": bool(seo),
        "has_thumbnail": bool(thumb),
        "thumbnail_url": enrich({"thumbnail_path": thumb["path"] if thumb else None},
                                "thumbnail_path").get("thumbnail_path_url"),
    }


@router.get("/{project_id}/activity")
def project_activity(project_id: int, limit: int = 30) -> list[dict[str, Any]]:
    get_project(project_id)
    return query_all(
        "SELECT * FROM activity_log WHERE project_id = ? ORDER BY id DESC LIMIT ?",
        (project_id, limit),
    )
