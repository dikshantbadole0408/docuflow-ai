"""Background music and sound design.

Every bed is synthesised locally with FFmpeg's `lavfi` sources, which makes the
library royalty-free by construction - no licensing risk, no downloads, no cost.
Users can also import their own licensed tracks, which always take priority.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from ..core.config import MUSIC_DIR
from ..core.db import execute, log_activity, query_all, query_one, utcnow
from ..core.logging import get_logger
from ..video_engine import ffmpeg_utils

log = get_logger(__name__)

BED_SECONDS = 90

# (root Hz, fifth Hz, lowpass, tremolo depth, tremolo rate, noise mix)
RECIPES: dict[str, dict[str, float]] = {
    "dramatic":   {"a": 55.0, "b": 82.41, "lowpass": 620, "depth": 0.55, "rate": 0.10, "noise": 0.05},
    "historical": {"a": 98.0, "b": 146.83, "lowpass": 900, "depth": 0.40, "rate": 0.14, "noise": 0.04},
    "mystery":    {"a": 73.42, "b": 110.0, "lowpass": 480, "depth": 0.65, "rate": 0.07, "noise": 0.07},
    "educational":{"a": 130.81, "b": 196.0, "lowpass": 1400, "depth": 0.30, "rate": 0.22, "noise": 0.03},
    "emotional":  {"a": 87.31, "b": 130.81, "lowpass": 780, "depth": 0.35, "rate": 0.12, "noise": 0.04},
    "ambient":    {"a": 65.41, "b": 98.0, "lowpass": 560, "depth": 0.25, "rate": 0.08, "noise": 0.06},
}

LABELS = {
    "dramatic": "Dramatic tension",
    "historical": "Historical strings",
    "mystery": "Mystery ambience",
    "educational": "Educational underscore",
    "emotional": "Emotional piano-pad",
    "ambient": "Neutral ambience",
}


def _bed_path(mood: str) -> Path:
    return MUSIC_DIR / f"bed_{mood}.mp3"


def ensure_bed(mood: str) -> Path:
    """Synthesise (once) and return a royalty-free music bed for a mood."""
    mood = mood if mood in RECIPES else "dramatic"
    target = _bed_path(mood)
    if target.exists() and target.stat().st_size > 20_000:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    r = RECIPES[mood]

    args = [
        "-f", "lavfi", "-i", f"sine=frequency={r['a']}:duration={BED_SECONDS}",
        "-f", "lavfi", "-i", f"sine=frequency={r['b']}:duration={BED_SECONDS}",
        "-f", "lavfi", "-i", f"anoisesrc=d={BED_SECONDS}:c=pink:a=0.25",
        "-filter_complex",
        (
            f"[0:a]volume=0.30,tremolo=f={r['rate']}:d={r['depth']}[low];"
            f"[1:a]volume=0.22,tremolo=f={r['rate'] * 1.7:.3f}:d={r['depth'] * 0.8:.3f}[mid];"
            f"[2:a]volume={r['noise']},lowpass=f={int(r['lowpass'])},highpass=f=80[air];"
            "[low][mid][air]amix=inputs=3:duration=longest:normalize=0,"
            "aecho=0.8:0.92:320|520:0.28|0.18,"
            f"afade=t=in:st=0:d=2.5,afade=t=out:st={BED_SECONDS - 3}:d=3,"
            "alimiter=limit=0.9[out]"
        ),
        "-map", "[out]", "-c:a", "libmp3lame", "-q:a", "5", str(target),
    ]
    try:
        ffmpeg_utils.run_ffmpeg(args, timeout=300)
    except Exception as exc:  # noqa: BLE001
        log.warning("Music synthesis failed for %s (%s); falling back to a sine pad", mood, exc)
        ffmpeg_utils.run_ffmpeg([
            "-f", "lavfi", "-i", f"sine=frequency={r['a']}:duration={BED_SECONDS}",
            "-af", f"lowpass=f={int(r['lowpass'])},afade=t=in:d=3,afade=t=out:st={BED_SECONDS - 3}:d=3",
            "-c:a", "libmp3lame", "-q:a", "5", str(target),
        ], timeout=300)
    return target


def library() -> list[dict[str, Any]]:
    items = []
    for mood in RECIPES:
        path = _bed_path(mood)
        items.append({
            "mood": mood,
            "label": LABELS.get(mood, mood),
            "exists": path.exists(),
            "path": str(path) if path.exists() else None,
            "source": "generated",
        })
    return items


def assign_music(project: dict[str, Any], mood: str | None = None) -> dict[str, Any]:
    """Make sure every mood used by the scenes has a bed, and record the assets."""
    project_id = int(project["id"])
    scenes = query_all(
        "SELECT DISTINCT music_mood FROM scenes WHERE project_id = ?", (project_id,)
    )
    moods = {s["music_mood"] for s in scenes if s["music_mood"]}
    if mood:
        moods = {mood}
    if not moods:
        moods = {"dramatic"}

    created = []
    for m in sorted(moods):
        path = ensure_bed(m)
        exists = query_one(
            "SELECT id FROM music_assets WHERE project_id = ? AND mood = ? AND path = ?",
            (project_id, m, str(path)),
        )
        duration = ffmpeg_utils.probe_duration(path)
        if not exists:
            execute(
                "INSERT INTO music_assets(project_id, mood, path, source, license, duration_sec,"
                " created_at) VALUES(?,?,?,?,?,?,?)",
                (project_id, m, str(path), "generated",
                 "Synthesised locally by DocuFlow AI - royalty free", duration, utcnow()),
            )
        created.append({"mood": m, "path": str(path), "duration": round(duration, 2)})

    log_activity(f"Music prepared ({', '.join(sorted(moods))})", "music", project_id)
    return {"moods": created, "library": library()}


def pick_bed_for_project(project_id: int, mood: str) -> Path:
    """Prefer a user-imported track for that mood, else the synthesised bed."""
    row = query_one(
        "SELECT path FROM music_assets WHERE project_id = ? AND mood = ? AND source != 'generated'"
        " ORDER BY id DESC LIMIT 1",
        (project_id, mood),
    )
    if row and Path(row["path"]).exists():
        return Path(row["path"])
    return ensure_bed(mood)


def import_music(project: dict[str, Any], mood: str, source_file: Path, source_name: str,
                 license_note: str = "User supplied - rights confirmed by the uploader") -> dict[str, Any]:
    project_id = int(project["id"])
    target_dir = MUSIC_DIR / f"project_{project_id:04d}"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{mood}_{source_name}"
    shutil.copyfile(source_file, target)
    duration = ffmpeg_utils.probe_duration(target)
    execute(
        "INSERT INTO music_assets(project_id, mood, path, source, license, duration_sec, created_at)"
        " VALUES(?,?,?,?,?,?,?)",
        (project_id, mood, str(target), "user", license_note, duration, utcnow()),
    )
    log_activity(f"Imported music track for {mood}", "music", project_id)
    return {"path": str(target), "duration": round(duration, 2), "mood": mood}


def project_music(project_id: int) -> list[dict[str, Any]]:
    return query_all(
        "SELECT * FROM music_assets WHERE project_id = ? ORDER BY id DESC", (project_id,)
    )
