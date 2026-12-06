"""Voiceover studio.

Providers (all free):
  piper  - fully offline neural TTS. Needs the piper binary plus .onnx models;
           only voices found on disk are offered.
  edge   - Microsoft Edge neural TTS (online, best quality). Default when no
           Piper models are installed. Tested voices: en-US-GuyNeural,
           en-US-AndrewNeural, en-US-BrianNeural, hi-IN-MadhurNeural.
  espeak - offline fallback if espeak-ng / espeak is installed.
  silent - last-resort safety net so the pipeline can still finish.

Only voices that the provider actually advertises are offered in the UI, and a
provider failure degrades to the next one instead of breaking the workflow.
"""
from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ..core.config import FFMPEG_BIN, VOICE_DIR, project_dir
from ..core.db import execute, get_setting, log_activity, query_all, query_one, utcnow
from ..core.logging import get_logger
from ..core.timeline import SCENE_TAIL_PAD
from ..core.utils import estimate_caption_duration
from ..video_engine import ffmpeg_utils
from . import piper

log = get_logger(__name__)

EDGE_VOICES: dict[str, list[dict[str, str]]] = {
    "en": [
        {"id": "en-US-GuyNeural", "label": "Guy - classic documentary", "style": "Deep documentary"},
        {"id": "en-US-AndrewNeural", "label": "Andrew - warm and confident", "style": "Natural conversational"},
        {"id": "en-US-BrianNeural", "label": "Brian - approachable narrator", "style": "Educational"},
        {"id": "en-GB-RyanNeural", "label": "Ryan - British historical", "style": "Historical narration"},
        {"id": "en-US-ChristopherNeural", "label": "Christopher - dramatic", "style": "Dramatic storytelling"},
    ],
    "hi": [
        {"id": "hi-IN-MadhurNeural", "label": "Madhur - Hindi male narrator", "style": "Deep documentary"},
    ],
}

STYLE_DEFAULT_VOICE = {
    "Deep documentary": {"en": "en-US-GuyNeural", "hi": "hi-IN-MadhurNeural"},
    "Natural conversational": {"en": "en-US-AndrewNeural", "hi": "hi-IN-MadhurNeural"},
    "Educational": {"en": "en-US-BrianNeural", "hi": "hi-IN-MadhurNeural"},
    "Dramatic storytelling": {"en": "en-US-ChristopherNeural", "hi": "hi-IN-MadhurNeural"},
    "Historical narration": {"en": "en-GB-RyanNeural", "hi": "hi-IN-MadhurNeural"},
}


def provider_name() -> str:
    return str(get_setting("tts_provider", "edge") or "edge").lower()


def espeak_binary() -> str | None:
    return shutil.which("espeak-ng") or shutil.which("espeak")


def provider_status() -> dict[str, Any]:
    provider = provider_name()
    piper_state = piper.status()
    detail = {
        "piper": "Piper - offline neural voices",
        "edge": "Microsoft Edge TTS - free, online, neural male voices",
        "espeak": "eSpeak NG - offline fallback",
        "silent": "Silence only - pipeline safety mode",
    }.get(provider, provider)
    available = True
    if provider == "espeak" and not espeak_binary():
        available = False
        detail = "eSpeak NG is not installed on this machine"
    if provider == "piper":
        available = bool(piper_state["installed"] and piper_state["models"])
        if available:
            detail = f"Piper - offline neural voices ({len(piper_state['models'])} model(s))"
        else:
            detail = piper_state["error"] or "Piper has no voice models installed"
    return {
        "provider": provider,
        "detail": detail,
        "available": available,
        "espeak": bool(espeak_binary()),
        "edge_installed": True,
        "piper": piper_state,
        "ffmpeg": bool(FFMPEG_BIN),
    }


def available_voices(language: str) -> list[dict[str, str]]:
    provider = provider_name()
    if provider == "piper":
        models = piper.voices_for(language)
        if models:
            return models
        # Configured for Piper but this language has no model: keep working with
        # Edge rather than offering a voice that cannot be produced.
        return EDGE_VOICES.get(language, EDGE_VOICES["en"])
    if provider == "edge":
        return EDGE_VOICES.get(language, EDGE_VOICES["en"])
    if provider == "espeak":
        mapping = {
            "en": [{"id": "en-us", "label": "eSpeak English (offline)", "style": "Educational"}],
            "hi": [{"id": "hi", "label": "eSpeak Hindi (offline)", "style": "Educational"}],
        }
        return mapping.get(language, mapping["en"])
    return [{"id": "silent", "label": "Silent (no voice)", "style": "Deep documentary"}]


def resolve_voice(project: dict[str, Any]) -> str:
    requested = (project.get("voice") or "").strip()
    voices = available_voices(project["language"])
    ids = {v["id"] for v in voices}
    if requested and requested in ids:
        return requested
    style = project.get("narration_style") or "Deep documentary"
    default = STYLE_DEFAULT_VOICE.get(style, {}).get(project["language"])
    if default and default in ids:
        return default
    key = "default_voice_hi" if project["language"] == "hi" else "default_voice_en"
    configured = str(get_setting(key, "") or "")
    if configured in ids:
        return configured
    return voices[0]["id"]


# --------------------------------------------------------------------------
# Synthesis
# --------------------------------------------------------------------------
def _edge_synthesize(text: str, voice: str, out_path: Path, rate: int, volume: int,
                     words_path: Path | None = None) -> None:
    """Synthesise with Edge TTS and capture word boundaries for exact captions."""
    import edge_tts

    async def _run() -> None:
        communicate = edge_tts.Communicate(
            text,
            voice=voice,
            rate=f"{rate:+d}%",
            volume=f"{volume:+d}%",
        )
        boundaries: list[dict[str, Any]] = []
        with out_path.open("wb") as handle:
            async for chunk in communicate.stream():
                kind = chunk.get("type")
                if kind == "audio":
                    handle.write(chunk["data"])
                elif kind == "WordBoundary":
                    # Edge reports 100-nanosecond ticks.
                    boundaries.append({
                        "t": round(chunk["offset"] / 10_000_000, 3),
                        "d": round(chunk["duration"] / 10_000_000, 3),
                        "w": chunk.get("text", ""),
                    })
        if words_path is not None and boundaries:
            words_path.write_text(
                json.dumps({"voice": voice, "words": boundaries}, ensure_ascii=False),
                encoding="utf-8",
            )

    asyncio.run(_run())


def _espeak_synthesize(text: str, voice: str, out_path: Path, rate: int) -> None:
    binary = espeak_binary()
    if not binary:
        raise RuntimeError("eSpeak NG is not installed")
    speed = max(80, min(300, 150 + rate))
    result = subprocess.run(
        [binary, "-v", voice or "en-us", "-s", str(speed), "-w", str(out_path), text],
        capture_output=True, text=True, timeout=300,
    )
    if result.returncode != 0:
        raise RuntimeError(f"eSpeak failed: {result.stderr[-300:]}")


def synthesize(text: str, language: str, voice: str, out_dir: Path, stem: str,
               rate: int = 0, volume: int = 0) -> tuple[Path, str]:
    """Synthesise speech and return (wav_path, provider_used)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    mp3_path = out_dir / f"{stem}.mp3"
    wav_path = out_dir / f"{stem}.wav"
    words_path = out_dir / f"{stem}.words.json"
    provider = provider_name()
    errors: list[str] = []

    attempts: list[str] = [provider, "edge", "espeak", "silent"]
    if "piper" not in attempts:
        attempts.insert(1, "piper")
    for attempt in attempts:
        try:
            if attempt == "piper":
                words_path.unlink(missing_ok=True)
                tmp_wav = out_dir / f"{stem}_piper.wav"
                piper.synthesize(text, voice, tmp_wav)
                ffmpeg_utils.make_wav(tmp_wav, wav_path)
                tmp_wav.unlink(missing_ok=True)
                return wav_path, "piper"
            if attempt == "edge":
                _edge_synthesize(text, voice, mp3_path, rate, volume, words_path)
                ffmpeg_utils.make_wav(mp3_path, wav_path)
                return wav_path, "edge"
            if attempt == "espeak":
                words_path.unlink(missing_ok=True)
                tmp_wav = out_dir / f"{stem}_espeak.wav"
                _espeak_synthesize(text, "hi" if language == "hi" else "en-us", tmp_wav, rate)
                ffmpeg_utils.make_wav(tmp_wav, wav_path)
                tmp_wav.unlink(missing_ok=True)
                return wav_path, "espeak"
            if attempt == "silent":
                words_path.unlink(missing_ok=True)
                seconds = estimate_caption_duration(text, language)
                ffmpeg_utils.silence_wav(wav_path, seconds)
                return wav_path, "silent"
        except Exception as exc:  # noqa: BLE001 - try the next provider
            errors.append(f"{attempt}: {exc}")
            log.warning("TTS provider %s failed: %s", attempt, exc)
    raise RuntimeError("All TTS providers failed: " + " | ".join(errors[-3:]))


# --------------------------------------------------------------------------
# Project-level generation
# --------------------------------------------------------------------------
def _scene_audio_path(project_id: int, scene_no: int) -> Path:
    directory = project_dir(project_id) / "audio"
    return directory


def generate_scene_audio(project: dict[str, Any], scene: dict[str, Any], force: bool = False) -> dict[str, Any]:
    project_id = int(project["id"])
    scene_id = int(scene["id"])
    narration = (scene["narration"] or "").strip()
    if not narration:
        return {"scene_id": scene_id, "status": "skipped", "reason": "empty narration"}

    existing = Path(scene["voice_path"]) if scene.get("voice_path") else None
    if existing and existing.exists() and not force:
        duration = float(scene.get("voice_duration") or ffmpeg_utils.probe_duration(existing))
        return {"scene_id": scene_id, "status": "cached", "duration": duration, "path": str(existing)}

    voice = resolve_voice(project)
    rate = int(get_setting("voice_speed", 0) or 0)
    volume = int(get_setting("voice_volume", 0) or 0)

    directory = _scene_audio_path(project_id, int(scene["scene_no"]))
    wav, used_provider = synthesize(
        narration, project["language"], voice, directory,
        stem=f"scene_{int(scene['scene_no']):02d}", rate=rate, volume=volume,
    )
    duration = ffmpeg_utils.probe_duration(wav)
    if duration <= 0:
        raise RuntimeError(f"Generated audio for scene {scene['scene_no']} is unreadable")

    scene_duration = round(duration + SCENE_TAIL_PAD, 3)
    now = utcnow()
    # The new file is the natural (speed 1.0) master; any older re-timed copies
    # are invalid now, so remove them to avoid stale audio being reused.
    for stale in directory.glob(f"scene_{int(scene['scene_no']):02d}_speed_*.wav"):
        stale.unlink(missing_ok=True)
    execute(
        "UPDATE scenes SET voice_path = ?, voice_base_path = ?, voice_speed = 1.0,"
        " voice_duration = ?, duration_sec = ?, updated_at = ? WHERE id = ?",
        (str(wav), str(wav), round(duration, 3), scene_duration, now, scene_id),
    )
    execute(
        "INSERT INTO voiceovers(project_id, scene_id, provider, voice_id, path, duration_sec,"
        " speed, volume, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
        (project_id, scene_id, used_provider, voice, str(wav), round(duration, 3), rate, volume, now),
    )
    return {
        "scene_id": scene_id,
        "status": "generated",
        "duration": round(duration, 3),
        "path": str(wav),
        "provider": used_provider,
        "voice": voice,
    }


def generate_all(project: dict[str, Any], scene_ids: list[int] | None = None,
                 force: bool = False) -> dict[str, Any]:
    project_id = int(project["id"])
    scenes = query_all(
        "SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,)
    )
    if scene_ids:
        wanted = set(scene_ids)
        scenes = [s for s in scenes if int(s["id"]) in wanted]
    if not scenes:
        raise RuntimeError("No scenes to narrate. Generate scenes first.")

    results: list[dict[str, Any]] = []
    errors: list[str] = []
    for scene in scenes:
        try:
            results.append(generate_scene_audio(project, scene, force=force))
        except Exception as exc:  # noqa: BLE001
            log.error("Voice generation failed for scene %s: %s", scene["scene_no"], exc)
            errors.append(f"Scene {scene['scene_no']}: {exc}")

    total = query_one(
        "SELECT COALESCE(SUM(voice_duration),0) AS d FROM scenes WHERE project_id = ?", (project_id,)
    )
    if results:
        execute(
            "UPDATE projects SET status = CASE WHEN status IN ('scenes_ready','scripted','researched','draft')"
            " THEN 'narrated' ELSE status END, updated_at = ? WHERE id = ?",
            (utcnow(), project_id),
        )
    from .scene_engine_proxy import reindex_project  # local import to avoid cycles

    reindex_project(project_id)
    log_activity(
        f"Voiceover generated for {len(results)} scene(s)"
        + (f", {len(errors)} failed" if errors else ""),
        "voice", project_id,
    )
    return {
        "generated": len([r for r in results if r["status"] == "generated"]),
        "cached": len([r for r in results if r["status"] == "cached"]),
        "errors": errors,
        "total_narration_seconds": round(float(total["d"] or 0), 2),
        "provider": provider_name(),
        "results": results,
    }


def merge_narration(project: dict[str, Any]) -> Path | None:
    """Concatenate all scene narration into one shareable MP3/WAV."""
    project_id = int(project["id"])
    scenes = query_all(
        "SELECT voice_path FROM scenes WHERE project_id = ? AND voice_path IS NOT NULL ORDER BY scene_no",
        (project_id,),
    )
    paths = [Path(s["voice_path"]) for s in scenes if s["voice_path"] and Path(s["voice_path"]).exists()]
    if not paths:
        return None

    work = project_dir(project_id) / "audio"
    list_file = work / "concat_list.txt"
    list_file.write_text(
        "".join(f"file '{p.resolve().as_posix()}'\n" for p in paths), encoding="utf-8"
    )
    out_mp3 = VOICE_DIR / f"project_{project_id:04d}_narration.mp3"
    ffmpeg_utils.run_ffmpeg(
        ["-f", "concat", "-safe", "0", "-i", str(list_file),
         "-c:a", "libmp3lame", "-q:a", "3", str(out_mp3)],
        timeout=600,
    )
    return out_mp3


def voice_summary(project_id: int) -> dict[str, Any]:
    rows = query_all(
        "SELECT id, scene_no, title, voice_path, voice_duration FROM scenes"
        " WHERE project_id = ? ORDER BY scene_no",
        (project_id,),
    )
    for row in rows:
        row["has_audio"] = bool(row.get("voice_path") and Path(row["voice_path"]).exists())
    total = sum(float(r.get("voice_duration") or 0) for r in rows)
    return {
        "scenes": rows,
        "voiced": len([r for r in rows if r["has_audio"]]),
        "total": len(rows),
        "narration_seconds": round(total, 2),
        "provider": provider_status(),
    }


def clear_scene_audio(scene_id: int) -> None:
    row = query_one("SELECT voice_path FROM scenes WHERE id = ?", (scene_id,))
    execute(
        "UPDATE scenes SET voice_path = NULL, voice_duration = NULL WHERE id = ?", (scene_id,)
    )
    if row and row.get("voice_path"):
        Path(row["voice_path"]).unlink(missing_ok=True)


def voice_check() -> dict[str, Any]:
    """Truthful capability report used by Settings + tests."""
    status = provider_status()
    if provider_name() == "piper":
        en = [v["id"] for v in piper.voices_for("en")]
        hi = [v["id"] for v in piper.voices_for("hi")]
        status["voices_en"] = en or [v["id"] for v in EDGE_VOICES["en"]]
        status["voices_hi"] = hi or [v["id"] for v in EDGE_VOICES["hi"]]
        status["using_fallback"] = not (en or hi)
    else:
        status["voices_en"] = [v["id"] for v in EDGE_VOICES["en"]]
        status["voices_hi"] = [v["id"] for v in EDGE_VOICES["hi"]]
    return status
