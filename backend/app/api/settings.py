"""Settings, environment diagnostics and storage management."""
from __future__ import annotations

import os
import platform
import subprocess
import sys
from typing import Any

from fastapi import APIRouter, HTTPException

from ..ai_engine import llm
from ..core.config import (
    APP_VERSION,
    ASPECTS,
    CATEGORIES,
    DEFAULT_SETTINGS,
    FFMPEG_BIN,
    FFPROBE_BIN,
    MUSIC_MOODS,
    NARRATION_STYLES,
    RESOLUTIONS,
    STORAGE_DIR,
    WORDS_PER_MINUTE,
)
from ..core.db import all_settings, get_setting, set_setting
from ..schemas import SettingsUpdate, StorageCleanupRequest
from ..services import music_engine, storage_service
from ..services.visual_engine import resolve_font
from ..voice_engine import tts
from ..youtube import client as yt

router = APIRouter(prefix="/api/settings", tags=["settings"])

EDITABLE = set(DEFAULT_SETTINGS.keys())

INT_KEYS = {"voice_speed", "voice_volume", "render_crf", "temp_retention_hours"}
FLOAT_KEYS = {"music_volume"}
BOOL_KEYS = {"burn_subtitles", "add_intro_outro", "use_wikimedia", "wikipedia_enabled"}


@router.get("")
def read_settings() -> dict[str, Any]:
    return {"values": all_settings(), "editable_keys": sorted(EDITABLE), "version": APP_VERSION}


@router.put("")
def update_settings(payload: SettingsUpdate) -> dict[str, Any]:
    applied: dict[str, Any] = {}
    rejected: list[str] = []
    for key, value in payload.values.items():
        if key not in EDITABLE:
            rejected.append(key)
            continue
        try:
            if key in INT_KEYS:
                value = int(value)
            elif key in FLOAT_KEYS:
                value = float(value)
            elif key in BOOL_KEYS:
                value = bool(value)
        except (TypeError, ValueError):
            rejected.append(key)
            continue
        set_setting(key, value)
        applied[key] = value
    return {"ok": True, "applied": applied, "rejected": rejected, "values": all_settings()}


@router.get("/environment")
def environment() -> dict[str, Any]:
    ffmpeg_version = None
    if FFMPEG_BIN:
        try:
            result = subprocess.run([FFMPEG_BIN, "-version"], capture_output=True, text=True, timeout=20)
            ffmpeg_version = result.stdout.splitlines()[0] if result.stdout else None
        except Exception:  # noqa: BLE001
            ffmpeg_version = "unknown"

    hindi_font = resolve_font("hi")
    return {
        "app_version": APP_VERSION,
        "python": sys.version.split()[0],
        "platform": f"{platform.system()} {platform.release()}",
        "storage_dir": str(STORAGE_DIR),
        "ffmpeg_path": FFMPEG_BIN,
        "ffprobe_path": FFPROBE_BIN,
        "ffmpeg_version": ffmpeg_version,
        "ffmpeg_ready": bool(FFMPEG_BIN and FFPROBE_BIN),
        "tts": tts.voice_check(),
        "blender": __import__(
            "app.services.blender_engine", fromlist=["status"]
        ).status(),
        "llm": llm.health(),
        "youtube": {
            "configured": yt.config()["configured"],
            "libraries_installed": yt.libraries_installed(),
            "connected": yt.status()["connected"],
        },
        "fonts": {
            "hindi": str(hindi_font) if hindi_font else None,
            "hindi_ready": bool(hindi_font),
        },
        "env_file_present": (STORAGE_DIR.parent / ".env").exists(),
        "music_beds": len([m for m in music_engine.library() if m["exists"]]),
    }


@router.get("/options")
def options() -> dict[str, Any]:
    return {
        "categories": CATEGORIES,
        "narration_styles": NARRATION_STYLES,
        "resolutions": list(RESOLUTIONS.keys()),
        "aspect_ratios": list(ASPECTS),
        "music_moods": MUSIC_MOODS,
        "words_per_minute": WORDS_PER_MINUTE,
        "durations": [5, 10, 15, 20, 30],
        "languages": [{"code": "en", "label": "English"}, {"code": "hi", "label": "हिन्दी / Hindi"}],
        "voices": {
            "en": tts.available_voices("en"),
            "hi": tts.available_voices("hi"),
        },
        "values": all_settings(),
    }


@router.get("/storage")
def storage() -> dict[str, Any]:
    return storage_service.usage()


@router.post("/storage/cleanup")
def cleanup(payload: StorageCleanupRequest) -> dict[str, Any]:
    if payload.scope in ("orphans", "all") and not payload.confirm:
        raise HTTPException(
            status_code=400,
            detail="Removing orphaned media requires confirm=true. Final exports and active "
                   "project files are never removed by this action.",
        )
    result: dict[str, Any] = {"temp": None, "orphans": None}
    if payload.scope in ("temp", "all"):
        result["temp"] = storage_service.cleanup_temp()
    if payload.scope in ("orphans", "all"):
        result["orphans"] = storage_service.cleanup_orphans()
    result["usage"] = storage_service.usage()
    return result


@router.get("/youtube/setup")
def youtube_setup() -> dict[str, Any]:
    return yt.status()
