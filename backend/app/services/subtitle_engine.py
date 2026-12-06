"""Subtitle generator.

Timing comes from the *render timeline* (:mod:`app.core.timeline`), so captions
line up with the video even though scenes overlap by 0.6 s during crossfades.
When the TTS engine reports word boundaries those are used directly (scaled if
the narration was later re-timed); otherwise words are distributed across the
measured audio duration. SRT is canonical, VTT is exported for YouTube and ASS
is generated for burn-in with an explicit Devanagari-capable font.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..core.config import project_dir
from ..core.db import execute, get_setting, log_activity, query_all, query_one, utcnow
from ..core.logging import get_logger
from ..core.timeline import SCENE_TAIL_PAD, XFADE, build_plan
from ..core.utils import ass_time, split_words, srt_time, vtt_time, word_count

log = get_logger(__name__)

MAX_WORDS_PER_CUE = {"en": 12, "hi": 9}
MIN_CUE = 0.9
MAX_CUE = 6.0
GAP = 0.04

SRT_BLOCK = re.compile(
    r"(\d+)\s*\n(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})\s*\n(.*?)(?=\n\s*\n|\Z)",
    re.S,
)


# --------------------------------------------------------------------------
# Timeline helpers
# --------------------------------------------------------------------------
def scene_windows(project: dict[str, Any], include_intro: bool | None = None) -> list[dict[str, Any]]:
    """Where each scene's speech actually starts/ends in the finished video."""
    project_id = int(project["id"])
    scenes = query_all("SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,))
    if include_intro is None:
        include_intro = bool(get_setting("add_intro_outro", True))
    segments, _ = build_plan(scenes, include_intro=include_intro, include_outro=include_intro)
    return [segment for segment in segments if segment["kind"] == "scene"]


def _word_file(scene: dict[str, Any]) -> Path | None:
    for key in ("voice_base_path", "voice_path"):
        raw = scene.get(key)
        if not raw:
            continue
        candidate = Path(raw).with_suffix(".words.json")
        if candidate.exists():
            return candidate
    return None


def _word_times(scene: dict[str, Any]) -> list[dict[str, float]] | None:
    path = _word_file(scene)
    if not path:
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    words = payload.get("words") if isinstance(payload, dict) else payload
    if not isinstance(words, list) or not words:
        return None
    return [
        {"start": float(item.get("t", 0)), "end": float(item.get("t", 0)) + float(item.get("d", 0))}
        for item in words
        if isinstance(item, dict)
    ]


def _chunk_ranges(chunks: list[str], words: list[dict[str, float]]) -> list[tuple[float, float]] | None:
    """Map caption chunks onto real word timings (None when they disagree)."""
    total = sum(max(1, word_count(chunk)) for chunk in chunks)
    if total != len(words):
        return None
    ranges: list[tuple[float, float]] = []
    cursor = 0
    for chunk in chunks:
        count = max(1, word_count(chunk))
        window = words[cursor:cursor + count]
        cursor += count
        if not window:
            return None
        ranges.append((window[0]["start"], window[-1]["end"]))
    return ranges


# --------------------------------------------------------------------------
# Cues
# --------------------------------------------------------------------------
def build_cues(project: dict[str, Any], include_intro: bool | None = None) -> list[dict[str, Any]]:
    """Split narration into timed cues aligned with the render timeline."""
    lang = project.get("language", "en")
    max_words = MAX_WORDS_PER_CUE.get(lang, 12)
    cues: list[dict[str, Any]] = []
    index = 1
    previous_end = 0.0

    for segment in scene_windows(project, include_intro):
        scene = segment["scene"]
        narration = (scene.get("narration") or "").strip()
        if not narration:
            continue
        window_start = float(segment["start"])
        window_duration = float(segment["duration"])
        spoken = float(scene.get("voice_duration") or 0)
        if spoken <= 0:
            spoken = max(1.5, window_duration - SCENE_TAIL_PAD)
        spoken = min(spoken, window_duration)

        chunks = split_words(narration, max_words)
        if not chunks:
            continue

        timings = _word_times(scene)
        ranges: list[tuple[float, float]] | None = None
        if timings:
            natural = timings[-1]["end"] - timings[0]["start"]
            scale = (spoken / natural) if natural > 0.2 else 1.0
            scaled = [
                {"start": item["start"] * scale, "end": item["end"] * scale}
                for item in timings
            ]
            ranges = _chunk_ranges(chunks, scaled)

        cursor = window_start
        for position, chunk in enumerate(chunks):
            if ranges:
                start = window_start + ranges[position][0]
                end = window_start + ranges[position][1]
            else:
                total_words = sum(max(1, word_count(c)) for c in chunks) or 1
                share = max(1, word_count(chunk)) / total_words
                start = cursor
                end = cursor + spoken * share
                cursor = end

            start = max(start, previous_end + GAP, window_start)
            end = max(end, start + MIN_CUE)
            end = min(end, start + MAX_CUE, window_start + spoken + 0.35, window_start + window_duration)
            if end <= start + 0.2:
                end = start + MIN_CUE

            cues.append({
                "index": index,
                "start": round(start, 3),
                "end": round(end, 3),
                "text": chunk,
                "scene_no": int(scene["scene_no"]),
            })
            previous_end = end
            index += 1

    # Guarantee monotonic, non-overlapping captions.
    for position in range(1, len(cues)):
        if cues[position]["start"] <= cues[position - 1]["end"]:
            cues[position]["start"] = round(cues[position - 1]["end"] + GAP, 3)
            if cues[position]["end"] <= cues[position]["start"]:
                cues[position]["end"] = round(cues[position]["start"] + 0.6, 3)
    return cues


def cues_to_srt(cues: list[dict[str, Any]]) -> str:
    return "\n".join(
        f"{cue['index']}\n{srt_time(cue['start'])} --> {srt_time(cue['end'])}\n{cue['text']}\n"
        for cue in cues
    )


def cues_to_vtt(cues: list[dict[str, Any]]) -> str:
    blocks = ["WEBVTT", ""]
    for cue in cues:
        blocks.append(f"{vtt_time(cue['start'])} --> {vtt_time(cue['end'])}\n{cue['text']}\n")
    return "\n".join(blocks)


def parse_srt(content: str) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = []

    def to_seconds(stamp: str) -> float:
        hours, minutes, rest = stamp.split(":")
        seconds, millis = rest.split(",")
        return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(millis) / 1000

    for match in SRT_BLOCK.finditer(content or ""):
        cues.append({
            "index": int(match.group(1)),
            "start": round(to_seconds(match.group(2)), 3),
            "end": round(to_seconds(match.group(3)), 3),
            "text": match.group(4).strip(),
        })
    return cues


def build_ass(cues: list[dict[str, Any]], font_name: str = "Noto Sans Devanagari",
              font_size: int = 44, highlight: bool = False, aspect: str = "16:9",
              offset_seconds: float = 0.0, position: str = "bottom",
              text_color: str = "&H00FFFFFF", outline: int | None = None,
              background: bool = True) -> str:
    """Build an ASS file for burn-in (Devanagari-safe, resolution scaled)."""
    play_w, play_h = (1920, 1080) if aspect != "9:16" else (1080, 1920)
    if aspect == "1:1":
        play_w, play_h = (1080, 1080)
    font_size = max(18, min(120, int(font_size) * play_h // 720))
    alignment = 8 if position == "top" else 2
    border_style = 3 if background else 1
    back_colour = "&H90000000" if background else "&H00000000"
    outline_width = outline if outline is not None else max(2, font_size // 12)

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_w}
PlayResY: {play_h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},{text_color},&H000000FF,&H00101010,{back_colour},-1,0,0,0,100,100,0,0,{border_style},{outline_width},{max(1, font_size // 20)},{alignment},{int(play_w * 0.07)},{int(play_w * 0.07)},{int(play_h * 0.055)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for cue in cues:
        text = cue["text"].replace("\n", " ").replace("{", "(").replace("}", ")")
        if highlight:
            text = "{\\c&H00D7FF&}" + text
        start = float(cue["start"]) + offset_seconds
        end = float(cue["end"]) + offset_seconds
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Default,,0,0,0,,{text}")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# Persistence
# --------------------------------------------------------------------------
def _style_from_settings(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    style = {
        "font_size": int(get_setting("subtitle_font_size", 44) or 44),
        "font_name": "Noto Sans Devanagari",
        "highlight_words": bool(get_setting("subtitle_highlight", False)),
        "position": str(get_setting("subtitle_position", "bottom") or "bottom"),
        "background": True,
    }
    if overrides:
        style.update({k: v for k, v in overrides.items() if v is not None})
    return style


def generate_subtitles(project: dict[str, Any], language: str | None = None,
                       font_size: int | None = None,
                       font_name: str | None = None,
                       highlight: bool | None = None,
                       style: dict[str, Any] | None = None,
                       include_intro: bool | None = None) -> dict[str, Any]:
    """Rebuild SRT/VTT/ASS from the measured narration and the render timeline."""
    project_id = int(project["id"])
    lang = language or project["language"]
    merged = _style_from_settings({
        "font_size": font_size, "font_name": font_name, "highlight_words": highlight,
        **(style or {}),
    })
    if include_intro is None:
        include_intro = bool(get_setting("add_intro_outro", True))

    cues = build_cues(project, include_intro=include_intro)
    if not cues:
        raise RuntimeError("No narration to subtitle. Generate the voiceover first.")

    srt = cues_to_srt(cues)
    vtt = cues_to_vtt(cues)
    directory = project_dir(project_id) / "subtitles"
    directory.mkdir(parents=True, exist_ok=True)
    srt_path = directory / f"subtitles_{lang}.srt"
    vtt_path = directory / f"subtitles_{lang}.vtt"
    ass_path = directory / f"subtitles_{lang}.ass"
    srt_path.write_text(srt, encoding="utf-8")
    vtt_path.write_text(vtt, encoding="utf-8")

    style_json = dict(merged)
    style_json["intro_offset"] = 0.0 if not include_intro else round(4.0 - XFADE, 3)
    style_json["include_intro"] = bool(include_intro)
    ass_path.write_text(
        build_ass(cues, font_name=merged["font_name"], font_size=merged["font_size"],
                  highlight=merged["highlight_words"], aspect=project["aspect_ratio"],
                  position=merged.get("position", "bottom")),
        encoding="utf-8",
    )

    execute("DELETE FROM subtitles WHERE project_id = ?", (project_id,))
    now = utcnow()
    for fmt, path, content in (("srt", srt_path, srt), ("vtt", vtt_path, vtt)):
        execute(
            "INSERT INTO subtitles(project_id, language, format, path, content, style_json,"
            " created_at) VALUES(?,?,?,?,?,?,?)",
            (project_id, lang, fmt, str(path), content, json.dumps(style_json), now),
        )
    execute(
        "UPDATE projects SET status = CASE WHEN status IN ('visuals_ready','narrated',"
        "'scenes_ready','scripted','researched','draft') THEN 'subtitled' ELSE status END,"
        " updated_at = ? WHERE id = ?",
        (now, project_id),
    )
    log_activity(f"Subtitles generated - {len(cues)} cues", "subtitles", project_id)
    return {
        "cues": len(cues),
        "srt_path": str(srt_path),
        "vtt_path": str(vtt_path),
        "ass_path": str(ass_path),
        "srt": srt,
        "vtt": vtt,
        "style": style_json,
    }


def get_subtitles(project_id: int) -> dict[str, Any]:
    rows = query_all("SELECT * FROM subtitles WHERE project_id = ? ORDER BY id", (project_id,))
    srt_row = next((r for r in rows if r["format"] == "srt"), None)
    cues = parse_srt(srt_row["content"]) if srt_row else []
    style: dict[str, Any] = {}
    if srt_row:
        try:
            style = json.loads(srt_row.get("style_json") or "{}")
        except json.JSONDecodeError:
            style = {}
    end = max((c["end"] for c in cues), default=0.0)
    from ..voice_engine import pacing

    return {
        "exists": bool(rows),
        "rows": rows,
        "cues": cues,
        "srt": srt_row["content"] if srt_row else "",
        "vtt": next((r["content"] for r in rows if r["format"] == "vtt"), ""),
        "language": srt_row["language"] if srt_row else None,
        "style": style,
        "max_cue_seconds": max((c["end"] - c["start"] for c in cues), default=0.0),
        "last_cue_end": round(end, 2),
    }


def update_srt(project: dict[str, Any], content: str) -> dict[str, Any]:
    project_id = int(project["id"])
    cues = parse_srt(content)
    if not cues:
        raise RuntimeError("That does not look like valid SRT content.")
    row = query_one(
        "SELECT * FROM subtitles WHERE project_id = ? AND format = 'srt'", (project_id,)
    )
    directory = project_dir(project_id) / "subtitles"
    directory.mkdir(parents=True, exist_ok=True)
    srt_path = directory / f"subtitles_{project['language']}.srt"
    srt_path.write_text(content, encoding="utf-8")
    if row:
        execute("UPDATE subtitles SET content = ?, path = ? WHERE id = ?",
                (content, str(srt_path), row["id"]))
    else:
        execute(
            "INSERT INTO subtitles(project_id, language, format, path, content, style_json,"
            " created_at) VALUES(?,?,?,?,?,?,?)",
            (project_id, project["language"], "srt", str(srt_path), content,
             json.dumps(_style_from_settings()), utcnow()),
        )
    return {"cues": len(cues)}


def export_path(project_id: int, fmt: str) -> Path | None:
    row = query_one(
        "SELECT path FROM subtitles WHERE project_id = ? AND format = ? ORDER BY id DESC LIMIT 1",
        (project_id, fmt),
    )
    if row and row["path"] and Path(row["path"]).exists():
        return Path(row["path"])
    return None


def ass_for_render(project: dict[str, Any], include_intro: bool = True) -> Path | None:
    """Fresh ASS for burn-in, rebuilt against the same timeline the video used."""
    project_id = int(project["id"])
    row = query_one(
        "SELECT * FROM subtitles WHERE project_id = ? AND format = 'srt' ORDER BY id DESC LIMIT 1",
        (project_id,),
    )
    if not row:
        return None
    try:
        style = json.loads(row.get("style_json") or "{}")
    except json.JSONDecodeError:
        style = {}

    stored_offset = float(style.get("intro_offset", 0.0) or 0.0)
    wanted_offset = 0.0 if not include_intro else round(4.0 - XFADE, 3)

    if abs(stored_offset - wanted_offset) < 0.001:
        cues = parse_srt(row["content"])
        offset = 0.0
    else:
        # The video was rendered with different intro settings: rebuild from the
        # scene timeline so captions still match the picture.
        cues = build_cues(project, include_intro=include_intro)
        offset = 0.0
    if not cues:
        return None

    path = project_dir(project_id) / "subtitles" / "burn.ass"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        build_ass(
            cues,
            font_name=style.get("font_name", "Noto Sans Devanagari"),
            font_size=int(style.get("font_size", 44)),
            highlight=bool(style.get("highlight_words", False)),
            aspect=project["aspect_ratio"],
            offset_seconds=offset,
            position=style.get("position", "bottom"),
        ),
        encoding="utf-8",
    )
    return path
