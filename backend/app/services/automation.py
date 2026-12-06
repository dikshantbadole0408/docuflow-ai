"""Automatic documentary production (Mode A).

Runs the whole pipeline in a background thread, reporting only real progress:
each stage advances when the underlying service actually finished, and the render
stage mirrors the FFmpeg job's own percentage.

Stages: research -> script -> scenes -> voice -> pacing -> visuals -> subtitles
        -> music -> render -> thumbnail -> SEO
"""
from __future__ import annotations

import json
import threading
import time
import traceback
from typing import Any

from ..ai_engine import script_engine
from ..core.db import execute, log_activity, query_all, query_one, utcnow
from ..core.logging import get_logger
from ..research_engine import engine as research_engine
from ..services import jobs, scene_engine, seo_engine, subtitle_engine, thumbnail_engine, visual_engine
from ..services import music_engine
from ..voice_engine import pacing, tts

log = get_logger(__name__)

STAGES: tuple[tuple[str, int, str], ...] = (
    ("research", 8, "Researching the topic"),
    ("script", 18, "Writing the script"),
    ("scenes", 26, "Planning the scene timeline"),
    ("voice", 36, "Generating narration"),
    ("pacing", 42, "Synchronising narration speed"),
    ("visuals", 54, "Collecting and assigning visuals"),
    ("subtitles", 60, "Building synchronised subtitles"),
    ("music", 64, "Preparing the soundtrack"),
    ("render", 96, "Rendering the documentary"),
    ("thumbnail", 98, "Designing the thumbnail"),
    ("seo", 100, "Writing title, description and chapters"),
)

_LOCK = threading.Lock()
_RUNNING: set[int] = set()
_CANCELLED: set[int] = set()


def _now() -> str:
    return utcnow()


def _update(run_id: int, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = _now()
    assignments = ", ".join(f"{key} = ?" for key in fields)
    execute(f"UPDATE automation_runs SET {assignments} WHERE id = ?", (*fields.values(), run_id))


def _check_cancel(run_id: int) -> None:
    if run_id in _CANCELLED:
        raise RuntimeError("Cancelled by the user")


def get(run_id: int) -> dict[str, Any] | None:
    run = query_one("SELECT * FROM automation_runs WHERE id = ?", (run_id,))
    if run:
        try:
            run["result"] = json.loads(run.get("result_json") or "{}")
        except json.JSONDecodeError:
            run["result"] = {}
        run["is_active"] = run["status"] in ("queued", "running")
    return run


def for_project(project_id: int, limit: int = 10) -> list[dict[str, Any]]:
    return query_all(
        "SELECT * FROM automation_runs WHERE project_id = ? ORDER BY id DESC LIMIT ?",
        (project_id, limit),
    )


def start(project: dict[str, Any], options: dict[str, Any] | None = None) -> dict[str, Any]:
    project_id = int(project["id"])
    with _LOCK:
        active = query_one(
            "SELECT id FROM automation_runs WHERE project_id = ? AND status IN ('queued','running')"
            " ORDER BY id DESC LIMIT 1",
            (project_id,),
        )
        if active:
            return {"run_id": int(active["id"]), "already_running": True}
        run_id = execute(
            "INSERT INTO automation_runs(project_id, status, stage, progress, message,"
            " created_at, updated_at) VALUES(?,?,?,?,?,?,?)",
            (project_id, "queued", "queued", 0, "Queued", _now(), _now()),
        )
    options = options or {}
    thread = threading.Thread(target=_run, args=(run_id, project, options),
                              name=f"automation-{run_id}", daemon=True)
    thread.start()
    log_activity("Automatic production started", "automation", project_id)
    return {"run_id": run_id, "already_running": False}


def cancel(run_id: int) -> dict[str, Any]:
    _CANCELLED.add(run_id)
    _update(run_id, message="Cancelling…")
    return {"run_id": run_id, "cancelling": True}


def _run(run_id: int, project: dict[str, Any], options: dict[str, Any]) -> None:
    project_id = int(project["id"])
    result: dict[str, Any] = {}
    _update(run_id, status="running", stage="research", progress=1, message="Starting…")
    execute("UPDATE projects SET production_mode = 'auto', updated_at = ? WHERE id = ?",
            (_now(), project_id))

    def stage(key: str, message: str | None = None) -> None:
        pct = next((p for k, p, _ in STAGES if k == key), 0)
        _update(run_id, stage=key, progress=pct, message=message or key.title())

    try:
        # 1. research -----------------------------------------------------
        stage("research")
        _check_cancel(run_id)
        existing = query_all(
            "SELECT id FROM research_sources WHERE project_id = ? LIMIT 1", (project_id,)
        )
        if options.get("refresh_research") or not existing:
            research = research_engine.generate_research(project, refresh=bool(options.get("refresh_research")))
            result["research_sources"] = len(research.get("sources") or [])
        else:
            result["research_sources"] = len(existing)

        # 2. script -------------------------------------------------------
        stage("script")
        _check_cancel(run_id)
        generated = script_engine.generate_script(
            project, regenerate=True, use_llm=bool(options.get("use_llm", True))
        )
        # generate_script returns {"script": <row>, "scenes": [...], ...}; the row
        # holds the text. Reading the outer dict as the row used to raise
        # KeyError('content') at this exact stage, so keep the unwrapping explicit.
        script = generated.get("script") or {}
        result["script_words"] = script.get("word_count")
        result["script_provider"] = generated.get("provider") or script.get("provider")

        # 3. scenes -------------------------------------------------------
        stage("scenes")
        _check_cancel(run_id)
        parsed = script_engine.parse_script_text(script.get("content") or "")
        if not parsed:
            raise RuntimeError("The generated script has no scene blocks")
        scenes = scene_engine.replace_scenes(project_id, parsed, project["language"])
        result["scenes"] = len(scenes)

        # 4. voice --------------------------------------------------------
        stage("voice")
        _check_cancel(run_id)
        voice = tts.generate_all(project, force=True)
        result["narration_seconds"] = voice.get("total_narration_seconds")
        if voice.get("errors"):
            raise RuntimeError("Narration failed: " + "; ".join(voice["errors"][:3]))

        # 5. pacing -------------------------------------------------------
        stage("pacing")
        _check_cancel(run_id)
        pacing_result = pacing.sync_project(project, rebuild_subtitles=False)
        result["retimed_scenes"] = pacing_result.get("retimed")

        # 6. visuals ------------------------------------------------------
        stage("visuals")
        _check_cancel(run_id)
        visuals = visual_engine.assign_visuals(project, force=True)
        result["visuals"] = {"stock": visuals.get("stock"), "generated": visuals.get("generated")}

        # 7. subtitles ----------------------------------------------------
        stage("subtitles")
        _check_cancel(run_id)
        subs = subtitle_engine.generate_subtitles(project)
        result["subtitle_cues"] = subs.get("cues")

        # 8. music --------------------------------------------------------
        stage("music")
        _check_cancel(run_id)
        music_engine.assign_music(project)

        # 9. render -------------------------------------------------------
        stage("render", "Rendering (real FFmpeg progress below)")
        _check_cancel(run_id)
        started = jobs.start_render(project, {
            "resolution": options.get("resolution") or project["resolution"],
            "aspect_ratio": options.get("aspect_ratio") or project["aspect_ratio"],
            "burn_subtitles": options.get("burn_subtitles", True),
            "add_music": options.get("add_music", True),
            "add_intro_outro": options.get("add_intro_outro", True),
            "fps": options.get("fps"),
        })
        job_id = int(started["job_id"])
        _update(run_id, render_job_id=job_id)
        deadline = time.time() + 6 * 3600
        while time.time() < deadline:
            _check_cancel(run_id)
            job = jobs.get_job(job_id) or {}
            if job.get("status") == "completed":
                break
            if job.get("status") == "failed":
                raise RuntimeError(f"Render failed: {job.get('error') or 'unknown error'}")
            pct = 64 + int(32 * float(job.get("progress") or 0) / 100.0)
            _update(run_id, progress=min(95, pct),
                    message=f"{job.get('stage')}: {job.get('message') or ''}"[:200])
            time.sleep(2)
        else:
            raise RuntimeError("Render timed out after 6 hours")

        final_job = jobs.get_job(job_id) or {}
        result["output_path"] = final_job.get("output_path")
        result["duration"] = final_job.get("total_duration")

        # 10. thumbnail ---------------------------------------------------
        stage("thumbnail")
        _check_cancel(run_id)
        try:
            thumb = thumbnail_engine.generate_thumbnail(project)
            result["thumbnail"] = thumb.get("path")
        except Exception as exc:  # noqa: BLE001 - not fatal for the film itself
            log.warning("Thumbnail generation failed: %s", exc)
            result["thumbnail_error"] = str(exc)

        # 11. SEO ---------------------------------------------------------
        stage("seo")
        _check_cancel(run_id)
        try:
            seo = seo_engine.generate_seo(project)
            result["seo_title"] = seo.get("title")
        except Exception as exc:  # noqa: BLE001
            log.warning("SEO generation failed: %s", exc)
            result["seo_error"] = str(exc)

        _update(run_id, status="completed", stage="done", progress=100,
                message="Documentary complete", result_json=json.dumps(result, ensure_ascii=False))
        log_activity("Automatic production finished", "automation", project_id)
    except Exception as exc:  # noqa: BLE001 - surfaced to the UI
        log.error("Automation run %s failed: %s\n%s", run_id, exc, traceback.format_exc())
        _update(run_id, status="failed", stage="failed", message="Production failed",
                error=str(exc)[:2000], result_json=json.dumps(result, ensure_ascii=False))
        log_activity(f"Automatic production failed: {str(exc)[:160]}", "error", project_id)
    finally:
        with _LOCK:
            _RUNNING.discard(run_id)
        _CANCELLED.discard(run_id)
