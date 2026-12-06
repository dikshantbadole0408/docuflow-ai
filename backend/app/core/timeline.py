"""Single source of truth for the render timeline.

The renderer, the subtitle generator and the editor timeline all call these
helpers. Previously the renderer compressed time with 0.6 s crossfades while the
subtitle builder used raw cumulative durations, so captions drifted ~0.6 s per
scene (5 s late by scene 12). Keeping the math in one place makes that class of
bug impossible.
"""
from __future__ import annotations

from typing import Any

XFADE = 0.6          # video crossfade overlap between two segments
INTRO_SECONDS = 4.0  # title card length
OUTRO_SECONDS = 4.5  # closing card length
SCENE_TAIL_PAD = 0.75  # silence after narration so speech never collides
DEFAULT_FPS = 24
SUPPORTED_FPS = (24, 25, 30)


def scene_duration(scene: dict[str, Any]) -> float:
    """Duration of a scene as it will appear in the final video.

    The measured narration sets the floor (a scene can never cut its own words),
    while an explicit `duration_sec` lets the editor give a scene more air.
    """
    voice = float(scene.get("voice_duration") or 0.0)
    planned = float(scene.get("duration_sec") or 0.0)
    if voice > 0:
        return round(max(voice + SCENE_TAIL_PAD, planned), 3)
    return round(max(planned, 3.0), 3)


def build_plan(scenes: list[dict[str, Any]], include_intro: bool = True,
               include_outro: bool = True) -> tuple[list[dict[str, Any]], float]:
    """Return the segment plan with absolute start times + the total duration.

    `start` already accounts for the crossfade overlap, so it is the real time at
    which a segment begins in the finished video.
    """
    segments: list[dict[str, Any]] = []
    if include_intro:
        segments.append({"kind": "intro", "duration": INTRO_SECONDS, "scene": None})
    for scene in scenes:
        segments.append({"kind": "scene", "duration": scene_duration(scene), "scene": scene})
    if include_outro:
        segments.append({"kind": "outro", "duration": OUTRO_SECONDS, "scene": None})

    if not segments:
        return [], 0.0

    cursor = 0.0
    for index, segment in enumerate(segments):
        segment["start"] = round(max(0.0, cursor - index * XFADE), 3)
        segment["end"] = round(segment["start"] + segment["duration"], 3)
        cursor += segment["duration"]

    total = round(sum(float(s["duration"]) for s in segments) - XFADE * (len(segments) - 1), 3)
    return segments, max(0.0, total)


def speech_start(segment: dict[str, Any]) -> float:
    return float(segment["start"])


def intro_offset(include_intro: bool = True) -> float:
    """Where scene 1's speech begins when an intro card is present."""
    return round(INTRO_SECONDS - XFADE, 3) if include_intro else 0.0


def format_timeline(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compact description used by API responses and the editor timeline."""
    rows = []
    for segment in segments:
        scene = segment.get("scene") or {}
        rows.append({
            "kind": segment["kind"],
            "scene_no": scene.get("scene_no"),
            "title": scene.get("title") or segment["kind"].title(),
            "start": segment["start"],
            "end": segment["end"],
            "duration": segment["duration"],
        })
    return rows
