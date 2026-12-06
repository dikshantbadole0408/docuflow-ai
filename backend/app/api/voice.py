"""Voice Studio endpoints (voices, pacing, waveform)."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..core.config import VOICE_DIR
from ..core.db import execute, get_setting, query_all, query_one, utcnow
from ..core.files import to_url
from ..schemas import VoiceRequest
from ..video_engine.ffmpeg_utils import probe_duration
from ..voice_engine import pacing, piper, tts
from .deps import get_project, get_scene

router = APIRouter(prefix="/api/voice", tags=["voice"])


class PreviewRequest(BaseModel):
    text: str = Field(min_length=2, max_length=600)
    language: str = "en"
    voice: str | None = None
    speed: int = Field(default=0, ge=-50, le=50)


@router.get("/status")
def provider_status() -> dict:
    return tts.voice_check()


@router.get("/voices")
def voices(language: str = "en") -> dict:
    lang = "hi" if language == "hi" else "en"
    return {
        "language": lang,
        "provider": tts.provider_status(),
        "voices": tts.available_voices(lang),
    }


@router.get("/models")
def piper_models() -> dict:
    """Which offline Piper voice models are actually installed."""
    return {
        "status": piper.status(),
        "models": piper.list_models(),
        "models_dir": str(piper.models_dir()),
    }


@router.post("/preview")
def preview(payload: PreviewRequest) -> dict:
    language = "hi" if payload.language == "hi" else "en"
    voice = payload.voice or tts.available_voices(language)[0]["id"]
    directory = VOICE_DIR / "previews"
    try:
        wav, provider = tts.synthesize(
            payload.text, language, voice, directory, stem="preview", rate=payload.speed
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"Voice preview failed: {exc}") from exc
    return {
        "url": to_url(wav),
        "path": str(wav),
        "provider": provider,
        "voice": voice,
        "duration": round(probe_duration(wav), 2),
    }


@router.post("/generate")
def generate(payload: VoiceRequest, project_id: int) -> dict:
    project = get_project(project_id)
    try:
        result = tts.generate_all(project, payload.scene_ids, force=payload.force)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Voice generation failed: {exc}") from exc
    result["summary"] = tts.voice_summary(project_id)
    return result


@router.get("/{project_id}")
def read_voice(project_id: int) -> dict:
    get_project(project_id)
    summary = tts.voice_summary(project_id)
    for scene in summary["scenes"]:
        scene["voice_url"] = to_url(scene.get("voice_path"))
    return summary


class PacingRequest(BaseModel):
    scene_ids: list[int] | None = None
    rebuild_subtitles: bool = True


class SpeedRequest(BaseModel):
    speed: float = Field(ge=0.85, le=1.20)
    apply: bool = True


@router.get("/{project_id}/pacing")
def pacing_report(project_id: int) -> dict:
    """Per-scene narration vs scene length, with the auto speed that would fit."""
    get_project(project_id)
    scenes = query_all(
        "SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,)
    )
    rows = [pacing.analyse_scene(scene) for scene in scenes]
    return {
        "scenes": rows,
        "needs_adjustment": len([r for r in rows if r["speed"] > 1.001]),
        "cannot_fit_naturally": len([r for r in rows if not r["fits"]]),
        "safe_min": pacing.SAFE_MIN,
        "safe_max": pacing.SAFE_MAX,
        "mode": str(get_setting("voice_speed_mode", "auto")),
        "presets": pacing.SPEED_PRESETS,
    }


@router.post("/{project_id}/pacing")
def sync_pacing(project_id: int, payload: PacingRequest | None = None) -> dict:
    """Apply automatic (or preset) speed so speech fits each scene."""
    project = get_project(project_id)
    payload = payload or PacingRequest()
    try:
        result = pacing.sync_project(
            project, scene_ids=payload.scene_ids,
            rebuild_subtitles=payload.rebuild_subtitles,
        )
    except pacing.PacingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Pacing failed: {exc}") from exc
    result["summary"] = tts.voice_summary(project_id)
    return result


@router.put("/scene/{scene_id}/speed")
def set_scene_speed(scene_id: int, payload: SpeedRequest) -> dict:
    scene = get_scene(scene_id)
    project = get_project(int(scene["project_id"]))
    execute("UPDATE scenes SET voice_speed = ?, updated_at = ? WHERE id = ?",
            (payload.speed, utcnow(), scene_id))
    if payload.apply:
        fresh = query_one("SELECT * FROM scenes WHERE id = ?", (scene_id,)) or scene
        result = pacing.sync_scene(project, fresh, rebuild_subtitles=True)
        return {"speed": payload.speed, "result": result}
    return {"speed": payload.speed, "result": {"status": "stored"}}


@router.get("/scene/{scene_id}/waveform")
def scene_waveform(scene_id: int, buckets: int = 180) -> dict:
    scene = get_scene(scene_id)
    try:
        return pacing.waveform(int(scene["project_id"]), scene_id, buckets)
    except pacing.PacingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{project_id}/export")
def export_narration(project_id: int) -> FileResponse:
    project = get_project(project_id)
    path = tts.merge_narration(project)
    if not path or not Path(path).exists():
        raise HTTPException(status_code=404, detail="Generate scene narration first.")
    return FileResponse(path, filename=f"{project['title'][:40]}_narration.mp3",
                        media_type="audio/mpeg")


@router.delete("/scene/{scene_id}")
def clear_scene(scene_id: int) -> dict:
    tts.clear_scene_audio(scene_id)
    return {"ok": True}
