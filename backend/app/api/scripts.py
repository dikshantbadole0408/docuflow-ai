"""Script Studio endpoints: generate, read, edit, export."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from ..ai_engine import script_engine
from ..core.config import project_dir
from ..core.db import execute, log_activity, query_one, utcnow
from ..core.utils import write_docx
from ..schemas import RegenerateSceneRequest, ScriptRequest, ScriptUpdate
from .deps import get_project

router = APIRouter(prefix="/api/scripts", tags=["scripts"])


@router.post("/generate")
def generate_script(payload: ScriptRequest, project_id: int) -> dict:
    project = get_project(project_id)
    try:
        result = script_engine.generate_script(
            project, regenerate=payload.regenerate, seed=payload.seed, use_llm=payload.use_llm
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Script generation failed: {exc}") from exc
    return {
        "script": result["script"],
        "provider": result["provider"],
        "reused": result.get("reused", False),
        "scene_count": len(result.get("scenes") or []),
    }


@router.get("/{project_id}")
def read_script(project_id: int) -> dict:
    get_project(project_id)
    script = query_one(
        "SELECT * FROM scripts WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project_id,)
    )
    return {"exists": bool(script), "script": script}


@router.put("/{project_id}")
def update_script(project_id: int, payload: ScriptUpdate) -> dict:
    """Save user edits. Never overwritten automatically afterwards."""
    get_project(project_id)
    script = query_one(
        "SELECT * FROM scripts WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project_id,)
    )
    words = len(payload.content.split())
    now = utcnow()
    if script:
        execute(
            "UPDATE scripts SET content = ?, word_count = ?, provider = ?, updated_at = ? WHERE id = ?",
            (payload.content, words, "user-edited", now, script["id"]),
        )
        script_id = script["id"]
    else:
        script_id = execute(
            "INSERT INTO scripts(project_id, language, content, word_count, estimated_seconds,"
            " provider, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?)",
            (project_id, get_project(project_id)["language"], payload.content, words, 0,
             "user-edited", now, now),
        )
    log_activity("Script saved (manual edit)", "script", project_id)
    return {"ok": True, "script": query_one("SELECT * FROM scripts WHERE id = ?", (script_id,))}


@router.post("/{project_id}/rewrite-scene")
def rewrite_scene(project_id: int, scene_no: int, payload: RegenerateSceneRequest) -> dict:
    """Rewrite a single scene in the saved script (expand / shorten / rewrite)."""
    project = get_project(project_id)
    script = query_one(
        "SELECT * FROM scripts WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project_id,)
    )
    if not script:
        raise HTTPException(status_code=400, detail="No script to edit yet.")

    scenes = script_engine.parse_script_text(script["content"])
    if not scenes or scene_no < 1 or scene_no > len(scenes):
        raise HTTPException(status_code=404, detail=f"Scene {scene_no} not found in the script.")

    target = scenes[scene_no - 1]
    target["narration"] = script_engine.rewrite_scene(
        project, target["narration"], payload.instruction
    )
    content = script_engine.format_script_text(project, scenes)
    execute(
        "UPDATE scripts SET content = ?, word_count = ?, provider = 'user-edited', updated_at = ?"
        " WHERE id = ?",
        (content, len(content.split()), utcnow(), script["id"]),
    )
    log_activity(f"Script scene {scene_no} {payload.instruction}d", "script", project_id)
    return {"scenes": scenes, "content": content}


@router.get("/{project_id}/export")
def export_script(project_id: int, fmt: str = Query(default="txt", pattern="^(txt|docx)$")) -> FileResponse:
    project = get_project(project_id)
    script = query_one(
        "SELECT * FROM scripts WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project_id,)
    )
    if not script:
        raise HTTPException(status_code=404, detail="No script to export.")

    directory = project_dir(project_id) / "exports"
    directory.mkdir(parents=True, exist_ok=True)
    safe_title = "".join(c for c in project["title"] if c.isalnum() or c in " -_")[:60].strip() or "script"

    if fmt == "txt":
        path = directory / f"{safe_title}.txt"
        path.write_text(script["content"], encoding="utf-8")
        return FileResponse(path, filename=f"{safe_title}.txt", media_type="text/plain")

    path = directory / f"{safe_title}.docx"
    paragraphs = [
        line for line in script["content"].splitlines() if line.strip()
    ]
    write_docx(path, project["title"], paragraphs)
    return FileResponse(
        path, filename=f"{safe_title}.docx",
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
