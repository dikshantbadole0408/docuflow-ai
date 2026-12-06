"""Narration pacing: fit speech into the scene without sounding robotic.

Rules implemented here (Part 3 of the upgrade brief):

* The measured narration is the floor of a scene - words are never cut.
* If the narration overruns its planned duration, speed it up with a chained
  FFmpeg `atempo` (pitch preserving) up to `SAFE_MAX`.
* Beyond the safe ceiling the scene is extended instead of speeding further.
* Slowing below `SAFE_MIN` is opt-in only, because it sounds unnatural.
* Timings are stored per scene so subtitles can be recalculated afterwards.

All derived audio is written next to the untouched synthesis output, so a scene
can always be re-timed from its natural narration.
"""
from __future__ import annotations

import json
import math
import wave
from pathlib import Path
from typing import Any

from ..core.config import project_dir
from ..core.db import execute, get_setting, log_activity, query_all, query_one, utcnow
from ..core.logging import get_logger
from ..core.timeline import SCENE_TAIL_PAD
from ..video_engine import ffmpeg_utils

log = get_logger(__name__)

SAFE_MIN = 0.85
SAFE_MAX = 1.20
SPEED_MODES = {
    "auto": "Automatic (fit narration to each scene)",
    "off": "Original speed (no adjustment)",
}

SPEED_PRESETS: dict[str, float] = {
    "very_slow": 0.88,
    "slow": 0.94,
    "natural": 1.0,
    "medium": 1.08,
    "fast": 1.15,
}


class PacingError(RuntimeError):
    pass


# --------------------------------------------------------------------------
# Audio helpers
# --------------------------------------------------------------------------
def atempo_chain(factor: float) -> str:
    """Build an atempo filter chain valid for any positive factor.

    A single atempo instance accepts 0.5-100.0 but quality degrades far outside
    0.5-2.0, so factors are split into steps of at most 2x.
    """
    factor = float(factor)
    if factor <= 0:
        raise PacingError("Speed factor must be positive")
    if abs(factor - 1.0) < 0.001:
        return "anull"
    parts: list[str] = []
    remaining = factor
    while remaining > 2.0:
        parts.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        parts.append("atempo=0.5")
        remaining /= 0.5
    parts.append(f"atempo={remaining:.5f}")
    return ",".join(parts)


def base_audio_path(scene: dict[str, Any]) -> Path | None:
    """The untouched narration for a scene (never a re-timed copy)."""
    for key in ("voice_base_path", "voice_path"):
        raw = scene.get(key)
        if raw and Path(raw).exists():
            return Path(raw)
    return None


def retimed_path(project_id: int, scene_no: int, speed: float) -> Path:
    directory = project_dir(project_id) / "audio"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"scene_{int(scene_no):02d}_speed_{speed:.3f}.wav"


def apply_speed(base: Path, target: Path, factor: float) -> Path:
    """Pitch-preserving time stretch of `base` into `target`."""
    if target.exists() and target.stat().st_size > 2000:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_utils.run_ffmpeg([
        "-i", str(base),
        "-af", atempo_chain(factor),
        "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le",
        str(target),
    ], timeout=300)
    duration = ffmpeg_utils.probe_duration(target)
    if duration <= 0.1:
        raise PacingError(f"Re-timed audio for {base.name} is unreadable")
    return target


# --------------------------------------------------------------------------
# Planning
# --------------------------------------------------------------------------
def analyse_scene(scene: dict[str, Any], max_speed: float = SAFE_MAX) -> dict[str, Any]:
    natural = float(scene.get("voice_duration") or 0.0)
    planned = float(scene.get("duration_sec") or 0.0)
    planned_usable = max(0.5, planned - SCENE_TAIL_PAD)
    if natural <= 0:
        return {
            "scene_id": int(scene["id"]),
            "scene_no": int(scene["scene_no"]),
            "natural_seconds": 0.0,
            "scene_seconds": round(planned, 3),
            "required_speed": 1.0,
            "speed": 1.0,
            "fits": False,
            "reason": "no narration yet",
        }
    required = natural / planned_usable if planned_usable > 0 else 1.0
    speed = 1.0 if required <= 1.02 else min(max_speed, required)
    fitted = natural / speed
    final_scene = max(planned, fitted + SCENE_TAIL_PAD)
    return {
        "scene_id": int(scene["id"]),
        "scene_no": int(scene["scene_no"]),
        "natural_seconds": round(natural, 3),
        "scene_seconds": round(final_scene, 3),
        "planned_seconds": round(planned, 3),
        "required_speed": round(required, 4),
        "speed": round(speed, 4),
        "fits": required <= max_speed,
        "extended": final_scene > planned + 0.05,
        "words": len((scene.get("narration") or "").split()),
    }


def scene_speed(scene: dict[str, Any]) -> float:
    """Explicit per-scene override, else the project-wide mode."""
    override = scene.get("voice_speed")
    if override:
        return max(SAFE_MIN, min(SAFE_MAX, float(override)))
    mode = str(get_setting("voice_speed_mode", "auto") or "auto").lower()
    if mode in SPEED_PRESETS:
        return SPEED_PRESETS[mode]
    return 1.0


# --------------------------------------------------------------------------
# Apply
# --------------------------------------------------------------------------
def sync_scene(project: dict[str, Any], scene: dict[str, Any],
               rebuild_subtitles: bool = False) -> dict[str, Any]:
    """Re-time one scene's narration to its planned duration."""
    project_id = int(project["id"])
    scene_id = int(scene["id"])
    base = base_audio_path(scene)
    natural = float(scene.get("voice_duration") or 0.0)
    planned = float(scene.get("duration_sec") or 0.0)

    if not base or natural <= 0:
        return {"scene_id": scene_id, "status": "skipped", "reason": "no narration"}

    override = scene.get("voice_speed")
    mode = str(get_setting("voice_speed_mode", "auto") or "auto").lower()

    if override:
        speed = max(SAFE_MIN, min(SAFE_MAX, float(override)))
        reason = "manual override"
    elif mode == "off":
        speed = 1.0
        reason = "speed mode off"
    else:
        usable = max(0.5, planned - SCENE_TAIL_PAD)
        required = natural / usable
        if required <= 1.02:
            speed = 1.0
            reason = "already fits"
        else:
            speed = min(SAFE_MAX, required)
            reason = "auto fit" if required <= SAFE_MAX else "auto fit at safe ceiling"

    if abs(speed - 1.0) < 0.005:
        execute(
            "UPDATE scenes SET voice_speed = 1.0, voice_path = ?, voice_duration = ?,"
            " duration_sec = ?, updated_at = ? WHERE id = ?",
            (str(base), round(natural, 3), round(max(planned, natural + SCENE_TAIL_PAD), 3),
             utcnow(), scene_id),
        )
        if rebuild_subtitles:
            _rebuild_subtitles(project)
        return {
            "scene_id": scene_id, "status": "unchanged", "speed": 1.0,
            "duration": round(natural, 3), "reason": reason,
        }

    target = retimed_path(project_id, int(scene["scene_no"]), speed)
    try:
        apply_speed(base, target, speed)
    except Exception as exc:  # noqa: BLE001
        log.error("Re-timing scene %s failed: %s", scene["scene_no"], exc)
        return {"scene_id": scene_id, "status": "failed", "error": str(exc), "speed": 1.0}

    new_natural = ffmpeg_utils.probe_duration(target)
    new_scene = round(max(planned, new_natural + SCENE_TAIL_PAD), 3)
    execute(
        "UPDATE scenes SET voice_speed = ?, voice_path = ?, voice_base_path = ?,"
        " voice_duration = ?, duration_sec = ?, updated_at = ? WHERE id = ?",
        (round(speed, 4), str(target), str(base), round(new_natural, 3), new_scene,
         utcnow(), scene_id),
    )
    execute(
        "INSERT INTO voiceovers(project_id, scene_id, provider, voice_id, path, duration_sec,"
        " speed, volume, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
        (project_id, scene_id, "atempo", str(round(speed, 3)), str(target),
         round(new_natural, 3), int(round((speed - 1) * 100)), 0, utcnow()),
    )

    if rebuild_subtitles:
        _rebuild_subtitles(project)

    return {
        "scene_id": scene_id,
        "status": "retimed",
        "speed": round(speed, 4),
        "reason": reason,
        "natural_seconds": round(natural, 3),
        "duration": round(new_natural, 3),
        "scene_seconds": new_scene,
        "extended": new_scene > planned + 0.05,
    }


def sync_project(project: dict[str, Any], scene_ids: list[int] | None = None,
                 rebuild_subtitles: bool = True) -> dict[str, Any]:
    project_id = int(project["id"])
    scenes = query_all("SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,))
    if scene_ids:
        wanted = set(scene_ids)
        scenes = [s for s in scenes if int(s["id"]) in wanted]
    if not scenes:
        raise PacingError("No scenes to synchronise")

    results = [sync_scene(project, scene) for scene in scenes]
    errors = [r for r in results if r.get("status") == "failed"]
    retimed = [r for r in results if r.get("status") == "retimed"]

    from ..services.scene_engine import reindex

    reindex(project_id)
    if rebuild_subtitles and retimed:
        _rebuild_subtitles(project)

    total = query_one(
        "SELECT COALESCE(SUM(voice_duration),0) AS d FROM scenes WHERE project_id = ?",
        (project_id,),
    )
    log_activity(
        f"Pacing synced - {len(retimed)} scene(s) re-timed", "voice", project_id,
    )
    return {
        "retimed": len(retimed),
        "unchanged": len([r for r in results if r.get("status") in ("unchanged", "skipped")]),
        "failed": len(errors),
        "errors": [e.get("error") for e in errors],
        "results": results,
        "narration_seconds": round(float(total["d"] or 0), 2),
        "max_speed": SAFE_MAX,
    }


def _rebuild_subtitles(project: dict[str, Any]) -> None:
    try:
        from ..services import subtitle_engine

        subtitle_engine.generate_subtitles(project, style=_subtitle_style())
    except Exception as exc:  # noqa: BLE001 - subtitles are rebuildable, never fatal here
        log.warning("Subtitle rebuild after re-timing failed: %s", exc)


def _subtitle_style() -> dict[str, Any]:
    raw = get_setting("subtitle_style", None)
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}
    return {}


# --------------------------------------------------------------------------
# Waveform (Voice Studio)
# --------------------------------------------------------------------------
def waveform(project_id: int, scene_id: int, buckets: int = 180) -> dict[str, Any]:
    scene = query_one(
        "SELECT * FROM scenes WHERE id = ? AND project_id = ?", (scene_id, project_id)
    )
    if not scene:
        raise PacingError("Scene not found")
    path = base_audio_path(scene)
    if not path or path.suffix.lower() != ".wav":
        return {"peaks": [], "duration": 0.0}
    try:
        with wave.open(str(path), "rb") as handle:
            frames = handle.getnframes()
            rate = handle.getframerate() or 48000
            width = handle.getsampwidth()
            raw = handle.readframes(frames)
    except (wave.Error, OSError) as exc:
        raise PacingError(f"Cannot read audio: {exc}") from exc

    if width != 2 or not raw:
        return {"peaks": [], "duration": round(frames / rate, 2) if rate else 0.0}

    import array

    samples = array.array("h")
    samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
    total = len(samples)
    size = max(1, math.ceil(total / buckets))
    peaks: list[float] = []
    for start in range(0, total, size):
        chunk = samples[start:start + size]
        chunk_peak = 0
        for value in chunk:
            magnitude = value if value >= 0 else -value
            if magnitude > chunk_peak:
                chunk_peak = magnitude
        peaks.append(round(chunk_peak / 32768.0, 3))
    return {
        "peaks": peaks[:buckets],
        "duration": round(frames / rate, 2) if rate else 0.0,
        "speed": float(scene.get("voice_speed") or 1.0),
    }
