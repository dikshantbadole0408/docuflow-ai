"""API router aggregation."""
from fastapi import APIRouter

from . import (
    animation,
    automation,
    dashboard,
    media,
    projects,
    render,
    research,
    scenes,
    scripts,
    seo,
    settings,
    subtitles,
    thumbnail,
    voice,
    youtube,
)

api_router = APIRouter()
for module in (
    animation, automation, dashboard, projects, research, scripts, scenes, voice, media,
    subtitles, render, thumbnail, seo, youtube, settings,
):
    api_router.include_router(module.router)

__all__ = ["api_router"]
