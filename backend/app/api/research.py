"""Research Studio endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..core.db import query_all
from ..core.files import enrich_many
from ..research_engine import engine
from ..schemas import ResearchRequest
from .deps import get_project

router = APIRouter(prefix="/api/research", tags=["research"])


@router.post("/generate")
def generate_research(payload: ResearchRequest, project_id: int) -> dict:
    project = get_project(project_id)
    try:
        return engine.generate_research(project, refresh=payload.refresh)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Research failed: {exc}") from exc


@router.get("/{project_id}")
def read_research(project_id: int) -> dict:
    get_project(project_id)
    return engine.get_research(project_id)


@router.delete("/{project_id}")
def clear_research(project_id: int) -> dict:
    get_project(project_id)
    from ..core.db import execute

    execute("DELETE FROM research_notes WHERE project_id = ?", (project_id,))
    execute("DELETE FROM research_sources WHERE project_id = ?", (project_id,))
    return {"ok": True}


@router.get("/{project_id}/sources")
def sources(project_id: int) -> list[dict]:
    get_project(project_id)
    return enrich_many(
        query_all("SELECT * FROM research_sources WHERE project_id = ? ORDER BY id", (project_id,))
    )
