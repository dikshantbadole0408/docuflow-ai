"""Automatic production (Mode A) endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..core.db import execute, utcnow
from ..services import automation
from .deps import get_project

router = APIRouter(prefix="/api/automation", tags=["automation"])


class AutomationRequest(BaseModel):
    resolution: str | None = None
    aspect_ratio: str | None = None
    burn_subtitles: bool = True
    add_music: bool = True
    add_intro_outro: bool = True
    fps: int | None = None
    use_llm: bool = True
    refresh_research: bool = False


@router.post("/start")
def start_automation(payload: AutomationRequest, project_id: int) -> dict:
    project = get_project(project_id)
    result = automation.start(project, payload.model_dump())
    if result.get("already_running"):
        return {**result, "message": "A production run is already in progress"}
    return {**result, "message": "Automatic production started"}


@router.get("/project/{project_id}")
def project_runs(project_id: int) -> dict:
    get_project(project_id)
    runs = automation.for_project(project_id)
    return {"runs": runs, "stages": [
        {"key": key, "progress": pct, "label": label} for key, pct, label in automation.STAGES
    ]}


@router.get("/{run_id}")
def run_status(run_id: int) -> dict:
    run = automation.get(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Automation run not found")
    if run.get("render_job_id"):
        from ..services import jobs

        run["render_job"] = jobs.get_job(int(run["render_job_id"]))
    return run


@router.post("/{run_id}/cancel")
def cancel_run(run_id: int) -> dict:
    run = automation.get(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Automation run not found")
    if run["status"] not in ("queued", "running"):
        return {"cancelled": False, "reason": f"Run is {run['status']}"}
    automation.cancel(run_id)
    return {"cancelled": True}
