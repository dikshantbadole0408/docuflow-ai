"""Tiny indirection so the voice engine can reindex scenes without a circular import."""
from __future__ import annotations

from ..services import scene_engine


def reindex_project(project_id: int) -> None:
    scene_engine.reindex(project_id)
