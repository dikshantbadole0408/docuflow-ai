"""YouTube SEO endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..schemas import SeoGenerateRequest, SeoUpdate
from ..services import seo_engine
from .deps import get_project

router = APIRouter(prefix="/api/seo", tags=["seo"])


@router.post("/generate")
def generate(payload: SeoGenerateRequest, project_id: int) -> dict:
    project = get_project(project_id)
    try:
        return seo_engine.generate_seo(project, use_llm=payload.use_llm)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"SEO generation failed: {exc}") from exc


@router.get("/{project_id}")
def read_seo(project_id: int) -> dict:
    get_project(project_id)
    return seo_engine.get_seo(project_id)


@router.put("/{project_id}")
def update_seo(project_id: int, payload: SeoUpdate) -> dict:
    project = get_project(project_id)
    try:
        return seo_engine.update_seo(project, payload.model_dump(exclude_none=True))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc
