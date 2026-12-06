"""FFmpeg video engine - the module that actually produces an MP4.

Pipeline (every step is real FFmpeg work, progress comes from FFmpeg itself):

  1. plan      - one shared timeline (`core.timeline`) for video, audio, subtitles
  2. scenes    - each scene becomes a clip: 1-3 animated shots (Ken Burns /
                 pans), atmosphere effects, motion-graphic overlays, and its
                 narration attached at exact length. A scene with a rendered
                 Blender clip uses that clip instead of the Ken Burns shots.
  3. assembly  - `xfade` cannot be used here: this FFmpeg build rejects the
                 intermediate stream with "current rate of 1/0 is invalid".
                 Each boundary is therefore rendered as its own short dissolve
                 clip, the bodies are trimmed to their exact planned length and
                 everything is concatenated once with the concat demuxer.
  4. audio     - each scene's narration is placed at its absolute start time with
                 `adelay` + `amix`, so speech is never crossfaded or clipped
  5. mux       - music bed ducked under narration, loudness normalised, optional
                 burned subtitles and watermark
  6. validate  - ffprobe + volumedetect on the finished file; a render only
                 counts as complete when validation passes

Scene clips are cached per project (keyed by their inputs, including the engine
and the Blender clip's mtime), so a failed or interrupted render resumes
instead of re-encoding everything.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any, Callable

from ..core.config import FONTS_DIR, TEMP_DIR, project_dir
from ..core.db import execute, get_setting, log_activity, query_all, utcnow
from ..core.logging import get_logger
from ..core.timeline import (
    DEFAULT_FPS,
    INTRO_SECONDS,
    OUTRO_SECONDS,
    XFADE,
    build_plan,
    format_timeline,
    scene_duration,
)
from ..services import music_engine, subtitle_engine, visual_engine, visual_planner
from ..services.visual_engine import output_size, resolve_font
from . import ffmpeg_utils, motion, validate
from .ffmpeg_utils import FFmpegError

log = get_logger(__name__)

CPU_PRESET = "veryfast"
SHOT_OVERLAP = 0.45


class RenderError(RuntimeError):
    def __init__(self, message: str, details: list[str] | None = None):
        super().__init__(message)
        self.details = details or []


def _p(progress: Callable[[str, int, str], None] | None, stage: str, pct: int, message: str) -> None:
    if progress:
        progress(stage, max(0, min(100, int(pct))), message)
    log.info("[%s %s%%] %s", stage, pct, message)


def _fps(options: dict[str, Any] | None = None) -> int:
    raw = (options or {}).get("fps") or get_setting("render_fps", DEFAULT_FPS)
    try:
        fps = int(raw)
    except (TypeError, ValueError):
        fps = DEFAULT_FPS
    return fps if fps in (24, 25, 30) else DEFAULT_FPS


# --------------------------------------------------------------------------
# Preparation
# --------------------------------------------------------------------------
def prepare_project(project: dict[str, Any], progress=None,
                    options: dict[str, Any] | None = None) -> None:
    """Make sure narration + visuals exist so rendering cannot fail late."""
    from .. import voice_engine

    project_id = int(project["id"])
    scenes = query_all("SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,))
    if not scenes:
        raise RenderError("This project has no scenes yet. Generate the script and scene plan first.")

    missing_voice = [
        s for s in scenes if not s.get("voice_path") or not Path(s["voice_path"]).exists()
    ]
    if missing_voice:
        _p(progress, "prepare", 2, f"Generating narration for {len(missing_voice)} scene(s)…")
        voice_engine.generate_all(project, force=False)

    scenes = query_all("SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,))
    missing_shots = [
        s for s in scenes
        if not s.get("image_path") or not Path(s["image_path"]).exists()
    ]
    if missing_shots:
        _p(progress, "prepare", 4, f"Collecting visuals for {len(missing_shots)} scene(s)…")
        visual_engine.assign_visuals(project, strategy="auto", force=False)

    # Automatic narration pacing: fit each scene's speech into its planned slot
    # before a single frame is encoded. Subtitles are rebuilt from the result.
    from ..voice_engine import pacing

    mode = str(get_setting("voice_speed_mode", "auto") or "auto").lower()
    if mode != "off":
        _p(progress, "prepare", 5, "Synchronising narration speed with scene length…")
        try:
            pacing.sync_project(project, rebuild_subtitles=True)
        except Exception as exc:  # noqa: BLE001 - pacing is an optimisation, not a blocker
            log.warning("Narration pacing failed, continuing at natural speed: %s", exc)
            try:
                subtitle_engine.generate_subtitles(project)
            except Exception:  # noqa: BLE001
                log.warning("Subtitle rebuild after pacing failure also failed", exc_info=True)


# --------------------------------------------------------------------------
# Scene overlays (motion graphics)
# --------------------------------------------------------------------------
def _scene_overlays(project: dict[str, Any], scene: dict[str, Any], duration: float,
                    size: tuple[int, int], work: Path) -> list[dict[str, Any]]:
    if not get_setting("auto_graphics", True):
        return []
    language = project.get("language", "en")
    accent = motion._accent(project)
    overlays: list[dict[str, Any]] = []
    graphics = visual_planner.graphics_for_scene(project, scene)
    base = work / "graphics"
    base.mkdir(parents=True, exist_ok=True)
    scene_no = int(scene.get("scene_no") or 1)

    # Graphics must finish before the crossfade tail: the dissolve reuses the
    # last 0.6 s of this clip, so an overlay that runs to the end would blend
    # into the next scene's title (two captions at once).
    safe_end = max(1.6, duration - XFADE - 1.0)

    # Scene 1 already gets a full chapter card; a second copy of the same title
    # as a lower third would stack two identical captions.
    if graphics.get("title") and duration > 3.0 and scene_no != 1:
        path = base / f"lower_{scene_no:03d}.png"
        motion.lower_third(graphics["title"], graphics.get("subtitle") or "",
                           size, accent, language, path, variant="title")
        overlays.append({
            "path": path, "start": 0.5,
            "end": min(safe_end, 4.6), "fade": 0.6,
        })

    if scene_no == 1 and graphics.get("title"):
        path = base / f"chapter_{scene_no:03d}.png"
        motion.chapter_card(scene_no, graphics["title"], size, accent, language, path)
        overlays.append({
            "path": path, "start": 0.2, "end": min(safe_end, 3.4), "fade": 0.7,
        })

    if graphics.get("date") and duration > 6.0:
        path = base / f"date_{scene_no:03d}.png"
        motion.lower_third(graphics["date"], graphics.get("date_label") or "",
                           size, accent, language, path, variant="date")
        start = min(duration * 0.45, safe_end - 3.0)
        overlays.append({
            "path": path, "start": max(0.4, start),
            "end": max(2.2, min(safe_end, start + 3.2)), "fade": 0.6,
        })
    return [o for o in overlays if o["end"] > o["start"] + 0.3]


# --------------------------------------------------------------------------
# Scene cache
# --------------------------------------------------------------------------
def _scene_cache_dir(project_id: int) -> Path:
    directory = project_dir(project_id) / "video" / "scenes"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _cache_key(project: dict[str, Any], scene: dict[str, Any], shots: list[dict[str, Any]],
               duration: float, size: tuple[int, int], fps: int,
               overlays: list[dict[str, Any]]) -> str:
    payload = {
        "scene": int(scene["id"]),
        "duration": round(duration, 3),
        "size": list(size),
        "fps": fps,
        "motion": [s.get("motion") for s in shots],
        "effects": scene.get("effects"),
        "transition": scene.get("transition"),
        "shots": [
            [str(s.get("path")), round(Path(s["path"]).stat().st_mtime, 0) if Path(s["path"]).exists() else 0]
            for s in shots
        ],
        "audio": [
            str(scene.get("voice_path")),
            round(Path(scene["voice_path"]).stat().st_mtime, 0)
            if scene.get("voice_path") and Path(scene["voice_path"]).exists() else 0,
        ],
        "overlays": [[o["start"], o["end"], str(o["path"])] for o in overlays],
        "graphics": bool(get_setting("auto_graphics", True)),
        "engine": scene.get("render_engine") or "ffmpeg",
        "blender": [
            str(scene.get("blender_clip_path")),
            round(Path(scene["blender_clip_path"]).stat().st_mtime, 0)
            if scene.get("blender_clip_path") and Path(scene["blender_clip_path"]).exists() else 0,
        ],
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _cached_scene(path: Path, expected: float) -> bool:
    if not path.exists() or path.stat().st_size < 5000:
        return False
    actual = ffmpeg_utils.probe_duration(path)
    return actual > 0 and abs(actual - expected) <= max(0.5, expected * 0.04)


# --------------------------------------------------------------------------
# One scene
# --------------------------------------------------------------------------
def _shot_timings(shots: list[dict[str, Any]], duration: float) -> list[float]:
    count = len(shots)
    per = (duration + SHOT_OVERLAP * (count - 1)) / count
    return [round(per, 3) for _ in range(count)]


def _render_scene(project: dict[str, Any], scene: dict[str, Any], duration: float,
                  size: tuple[int, int], fps: int, work: Path, crf: int,
                  progress=None, pct: int = 10) -> dict[str, Any]:
    """Render one scene to a cached MP4 (video + narration)."""
    project_id = int(project["id"])
    scene_no = int(scene["scene_no"])
    shots = visual_engine.ensure_shots(project, scene, size)

    overlays = _scene_overlays(project, scene, duration, size, work)
    key = _cache_key(project, scene, shots, duration, size, fps, overlays)
    cache_dir = _scene_cache_dir(project_id)
    final_path = cache_dir / f"scene_{scene_no:03d}_{key}.mp4"

    if _cached_scene(final_path, duration):
        _p(progress, "segments", pct, f"Scene {scene_no} reused from cache")
        return {"path": final_path, "duration": duration, "cached": True, "error": None}

    # A Blender clip is a rendered 3D scene, not a still: normalise it to the
    # exact frame size and duration, then attach narration like any other clip.
    blender_clip = scene.get("blender_clip_path")
    if scene.get("render_engine") == "blender" and blender_clip and Path(blender_clip).exists():
        _p(progress, "segments", pct, f"Scene {scene_no} using Blender 3D render")
        normalised = work / f"scene_{scene_no:03d}_blender.mp4"
        _trim_clip(Path(blender_clip), 0.0, duration, normalised, fps, size, crf)
        audio_path = Path(scene["voice_path"]) if scene.get("voice_path") else None
        if audio_path and not audio_path.exists():
            audio_path = None
        motion.finish_scene(normalised, audio_path, duration, size, fps, final_path,
                            overlays=overlays, crf=crf)
        if not _cached_scene(final_path, duration):
            raise RenderError(
                f"Scene {scene_no} Blender clip does not match the plan ({duration:.2f}s)"
            )
        for stale in cache_dir.glob(f"scene_{scene_no:03d}_*.mp4"):
            if stale.name != final_path.name:
                stale.unlink(missing_ok=True)
        return {"path": final_path, "duration": duration, "cached": False,
                "engine": "blender", "error": None}

    if not shots:
        raise RenderError(f"Scene {scene_no} has no usable visual")

    timings = _shot_timings(shots, duration)
    base_effects = scene.get("effects")
    try:
        effects = json.loads(base_effects) if isinstance(base_effects, str) and base_effects else []
    except json.JSONDecodeError:
        effects = []
    if not isinstance(effects, list):
        effects = []

    shot_dir = work / "shots"
    shot_dir.mkdir(parents=True, exist_ok=True)
    clips: list[dict[str, Any]] = []
    for index, shot in enumerate(shots):
        shot_path = Path(shot["path"])
        shot_motion = shot.get("motion") or motion.pick_motion(scene_no, index, len(shots))
        shot_effects = list(effects)
        if shot.get("effect"):
            shot_effects.append(shot["effect"])
        clip_path = shot_dir / f"s{scene_no:03d}_{index + 1:02d}.mp4"
        if shot.get("kind") == "video":
            motion.render_video_shot(shot_path, timings[index], size, fps, clip_path, crf)
        else:
            motion.render_image_shot(shot_path, timings[index], size, fps,
                                     shot_motion, shot_effects, clip_path, crf)
        clips.append({"path": clip_path, "duration": timings[index]})

    if len(clips) > 1:
        joined = work / f"scene_{scene_no:03d}_joined.mp4"
        motion.concat_shots(clips, joined, fps, transition="fade", overlap=SHOT_OVERLAP)
        video_input = joined
    else:
        video_input = clips[0]["path"]

    audio_path = Path(scene["voice_path"]) if scene.get("voice_path") else None
    if audio_path and not audio_path.exists():
        audio_path = None
    motion.finish_scene(video_input, audio_path, duration, size, fps, final_path,
                        overlays=overlays, crf=crf)

    if not _cached_scene(final_path, duration):
        raise RenderError(
            f"Scene {scene_no} rendered to {final_path.name} but the duration does not match "
            f"the plan ({duration:.2f}s)"
        )

    # Drop superseded cache entries for this scene to keep the folder small.
    for stale in cache_dir.glob(f"scene_{scene_no:03d}_*.mp4"):
        if stale.name != final_path.name:
            stale.unlink(missing_ok=True)

    return {"path": final_path, "duration": duration, "cached": False, "error": None}


# --------------------------------------------------------------------------
# Video assembly
# --------------------------------------------------------------------------
def _trim_clip(source: Path, start: float, duration: float, out: Path, fps: int,
               size: tuple[int, int], crf: int = 20) -> Path:
    """Exact re-encode of a slice, normalised so parts can be concatenated."""
    width, height = size
    ffmpeg_utils.run_ffmpeg([
        "-i", str(source), "-ss", f"{max(0.0, start):.3f}", "-t", f"{duration:.3f}",
        "-an", "-vf",
        f"fps={fps},scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1,format=yuv420p,setpts=PTS-STARTPTS",
        "-c:v", "libx264", "-preset", CPU_PRESET, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-r", str(fps), "-video_track_timescale", "90000",
        str(out),
    ], timeout=1800)
    return out


def _transition_clip(left: Path, right: Path, out: Path, fps: int, size: tuple[int, int],
                     transition: str, pad: float = 0.0) -> Path:
    """Render the overlap between two segments as a dissolve clip.

    `xfade` is unusable here: this FFmpeg build reports "current rate of 1/0 is
    invalid" for every trimmed/chained input. `blend` mixes two normalised 0.6 s
    windows by timestamp instead, which is deterministic and needs no frame-rate
    metadata.
    """
    width, height = size
    left_duration = ffmpeg_utils.probe_duration(left)
    start = max(0.0, left_duration - XFADE)
    normalise = (
        f"fps={fps},scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1,format=yuv420p,"
        f"trim=duration={XFADE + 0.08:.3f},setpts=PTS-STARTPTS"
    )
    if transition == "fadeblack":
        expr = (f"if(lt(T,{XFADE / 2:.3f}),A*(1-T/{XFADE / 2:.3f}),"
                f"B*((T-{XFADE / 2:.3f})/{XFADE / 2:.3f}))")
    elif transition == "fadewhite":
        expr = (f"if(lt(T,{XFADE / 2:.3f}),A+(255-A)*(T/{XFADE / 2:.3f}),"
                f"B+(255-B)*(1-(T-{XFADE / 2:.3f})/{XFADE / 2:.3f}))")
    else:
        # Cross dissolve for fade / dissolve / wipe / slide requests.
        expr = f"A*(1-T/{XFADE:.3f})+B*(T/{XFADE:.3f})"

    ffmpeg_utils.run_ffmpeg([
        "-ss", f"{start:.3f}", "-i", str(left), "-i", str(right),
        "-filter_complex",
        f"[0:v]{normalise}[a];[1:v]{normalise}[b];"
        f"[a][b]blend=all_expr='{expr}',format=yuv420p,"
        f"tpad=stop_mode=clone:stop_duration=0.12[v]",
        "-map", "[v]", "-an", "-t", f"{XFADE:.3f}",
        "-c:v", "libx264", "-preset", CPU_PRESET, "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(fps), "-video_track_timescale", "90000",
        str(out),
    ], timeout=1200)
    return out


def _crossfade_video(segments: list[dict[str, Any]], out_path: Path, fps: int,
                     progress=None, pct_range: tuple[int, int] = (70, 84)) -> None:
    """Join segments with real dissolves, boundary by boundary.

    Layout: body0, dissolve0, body1, dissolve1, ... bodyN
    Each dissolve owns the 0.6 s overlap, so total length equals the plan.
    """
    if len(segments) == 1:
        ffmpeg_utils.run_ffmpeg(["-i", str(segments[0]["path"]), "-c", "copy", str(out_path)],
                                timeout=900)
        return

    durations = [
        round(ffmpeg_utils.probe_duration(Path(s["path"])) or float(s["duration"]), 3)
        for s in segments
    ]
    size = ffmpeg_utils.video_size(segments[0]["path"]) or (1280, 720)
    work = out_path.parent / "join"
    work.mkdir(parents=True, exist_ok=True)

    valid = {"fade", "fadeblack", "fadewhite", "dissolve", "smoothleft", "wipeleft",
             "slideup", "circleopen", "radial"}
    expected = sum(durations) - XFADE * (len(segments) - 1)
    try:
        _dissolve_join(segments, durations, size, work, fps, expected, out_path, progress,
                       pct_range, valid)
    except FFmpegError as exc:
        log.warning("Dissolve join failed, using hard cuts: %s", exc.stderr[-300:])
        # Hard cuts have no overlap, so the full sum of the segments is expected.
        _hard_concat(segments, out_path, progress, pct_range, total=sum(durations), fps=fps)
        return

    actual = ffmpeg_utils.probe_duration(out_path)
    if actual < expected - 1.5:
        log.warning("Dissolve join produced %.2fs of %.2fs, using hard cuts", actual, expected)
        _hard_concat(segments, out_path, progress, pct_range, total=sum(durations), fps=fps)


def _dissolve_join(segments: list[dict[str, Any]], durations: list[float], size: tuple[int, int],
                   work: Path, fps: int, expected: float, out_path: Path, progress,
                   pct_range: tuple[int, int], valid: set[str]) -> None:
    parts: list[Path] = []
    total_steps = len(segments) * 2
    step = 0
    for index, segment in enumerate(segments):
        # Each boundary consumes exactly XFADE of timeline, taken half from the
        # end of one segment and half from the start of the next.
        head = XFADE if index > 0 else 0.0
        tail = durations[index] - head - (XFADE if index < len(segments) - 1 else 0.0)
        tail = max(0.4, tail)
        body = _trim_clip(Path(segment["path"]), head, tail, work / f"body_{index:03d}.mp4",
                          fps, size)
        parts.append(body)
        step += 1
        if progress:
            low, high = pct_range
            _p(progress, "transitions", int(low + (high - low) * step / total_steps),
               f"Preparing segment {index + 1}/{len(segments)}")

        if index < len(segments) - 1:
            transition = segments[index + 1].get("transition") or "fade"
            if transition not in valid:
                transition = "fade"
            clip = _transition_clip(Path(segment["path"]), Path(segments[index + 1]["path"]),
                                    work / f"dissolve_{index:03d}.mp4", fps, size, transition)
            parts.append(clip)
            step += 1
            if progress:
                low, high = pct_range
                _p(progress, "transitions", int(low + (high - low) * step / total_steps),
                   f"Dissolve {index + 1}/{len(segments) - 1} ({transition})")

    list_file = work / "join.txt"
    list_file.write_text(
        "".join(f"file '{p.resolve().as_posix()}'\n" for p in parts), encoding="utf-8"
    )
    ffmpeg_utils.run_ffmpeg([
        "-f", "concat", "-safe", "0", "-i", str(list_file),
        "-an", "-fflags", "+genpts", "-vf", f"fps={fps},setpts=N/FRAME_RATE/TB",
        "-c:v", "libx264", "-preset", CPU_PRESET, "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(fps), "-t", f"{expected:.3f}",
        "-video_track_timescale", "90000", str(out_path),
    ], timeout=3600)

    shutil.rmtree(work, ignore_errors=True)


def _hard_concat(segments: list[dict[str, Any]], out_path: Path, progress=None,
                 pct_range: tuple[int, int] = (70, 84), total: float | None = None,
                 fps: int = DEFAULT_FPS) -> None:
    """Plain concat demuxer fallback.

    The demuxer trusts input timestamps, so a segment with a different time base
    produces garbage duration (558 s for a 76 s film before this was fixed).
    Timestamps are regenerated and the output is hard-trimmed to the plan.
    """
    list_file = out_path.parent / "concat_fallback.txt"
    list_file.write_text(
        "".join(f"file '{Path(s['path']).resolve().as_posix()}'\n" for s in segments),
        encoding="utf-8",
    )
    expected = total or sum(float(s["duration"]) for s in segments)
    args = [
        "-f", "concat", "-safe", "0", "-i", str(list_file),
        "-an", "-fflags", "+genpts", "-vf", f"fps={fps},setpts=N/FRAME_RATE/TB,"
        f"scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2",
        "-c:v", "libx264", "-preset", CPU_PRESET, "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(fps), "-t", f"{expected:.3f}",
        "-video_track_timescale", "90000", str(out_path),
    ]
    ffmpeg_utils.run_ffmpeg(args, timeout=3600)
    actual = ffmpeg_utils.probe_duration(out_path)
    if actual < expected - 1.0:
        raise RenderError(
            f"Segment assembly produced {actual:.1f}s but the plan needs {expected:.1f}s. "
            "Scene clips are cached - retry the render."
        )
    _p(progress, "transitions", pct_range[1], "Segments joined (hard cut fallback)")


def _assemble_audio(items: list[dict[str, Any]], total: float, out_path: Path) -> Path:
    """Place each scene's narration at its absolute start time.

    Using adelay + amix (instead of acrossfade) means speech is never faded or
    truncated at scene boundaries, and the audio length always matches `total`.
    """
    if not items:
        ffmpeg_utils.run_ffmpeg([
            "-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=48000:cl=stereo",
            "-c:a", "aac", "-b:a", "192k", str(out_path),
        ], timeout=300)
        return out_path

    args: list[str] = []
    parts: list[str] = []
    labels: list[str] = []
    for index, item in enumerate(items):
        args += ["-i", str(item["path"])]
        delay_ms = max(0, int(round(float(item["start"]) * 1000)))
        label = f"a{index}"
        parts.append(
            f"[{index}:a]aresample=48000,adelay={delay_ms}:all=1,"
            f"atrim=0:{total:.3f},asetpts=N/SR/TB[{label}]"
        )
        labels.append(f"[{label}]")

    # Pad to the full timeline: without this the audio stream ends with the last
    # spoken word and the closing card plays with a short/absent audio track.
    parts.append(
        "".join(labels)
        + f"amix=inputs={len(labels)}:duration=longest:normalize=0:dropout_transition=0,"
          f"apad=whole_dur={total:.3f},atrim=0:{total:.3f},alimiter=limit=0.96[mixed]"
    )
    args += [
        "-filter_complex", ";".join(parts), "-map", "[mixed]",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-t", f"{total:.3f}", str(out_path),
    ]
    ffmpeg_utils.run_ffmpeg(args, timeout=1800)
    return out_path


# --------------------------------------------------------------------------
# Final mux
# --------------------------------------------------------------------------
def _final_mux(video: Path, audio: Path, music: Path | None, total: float, out_path: Path,
               subtitles: Path | None, watermark: str | None, music_volume: float,
               progress=None, fps: int = DEFAULT_FPS) -> None:
    work = out_path.parent
    args: list[str] = ["-i", str(video), "-i", str(audio)]
    has_music = bool(music and Path(music).exists())
    if has_music:
        args += ["-stream_loop", "-1", "-i", str(music)]
        music_index = 2
    else:
        music_index = None

    vfilters: list[str] = []
    if subtitles and Path(subtitles).exists():
        ass_target = work / "burn.ass"
        shutil.copyfile(subtitles, ass_target)
        fonts_target = work / "fonts"
        fonts_target.mkdir(exist_ok=True)
        if FONTS_DIR.exists():
            for font in FONTS_DIR.glob("*.ttf"):
                shutil.copyfile(font, fonts_target / font.name)
        vfilters.append(
            f"ass=filename={ffmpeg_utils.escape_filter_path(ass_target)}"
            f":fontsdir={ffmpeg_utils.escape_filter_path(fonts_target)}"
        )

    if watermark:
        font_path = resolve_font("en")
        if font_path:
            wm_target = work / "wm.ttf"
            shutil.copyfile(font_path, wm_target)
            safe_text = watermark.replace("'", "").replace(":", " ").replace("\\", " ")[:40]
            vfilters.append(
                "drawtext=fontfile=" + ffmpeg_utils.escape_filter_path(wm_target)
                + ":text='" + safe_text + "':fontcolor=white@0.55:fontsize=26"
                ":x=w-tw-36:y=h-th-30:box=1:boxcolor=black@0.25:boxborderw=10"
            )

    parts: list[str] = []
    if has_music and music_index is not None:
        fade_out_start = max(0.0, total - 3.0)
        parts.append(
            f"[{music_index}:a]volume={music_volume:.3f},"
            f"afade=t=in:st=0:d=2.5,afade=t=out:st={fade_out_start:.2f}:d=3[mus]"
        )
        parts.append(
            "[1:a][mus]amix=inputs=2:duration=first:normalize=0:dropout_transition=0,"
            "alimiter=limit=0.95,loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
        )
    else:
        parts.append("[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[aout]")

    if vfilters:
        parts.append("[0:v]" + ",".join(vfilters) + "[vout]")
        video_map = "[vout]"
    else:
        video_map = "0:v"

    args += ["-filter_complex", ";".join(parts), "-map", video_map, "-map", "[aout]"]
    if vfilters:
        args += ["-c:v", "libx264", "-preset", CPU_PRESET, "-crf", "20",
                 "-pix_fmt", "yuv420p", "-r", str(fps)]
    else:
        args += ["-c:v", "copy"]
    args += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.3f}",
             "-movflags", "+faststart", str(out_path)]

    def _cb(ratio: float) -> None:
        _p(progress, "mux", int(88 + 10 * ratio), "Mixing music, subtitles and loudness…")

    try:
        ffmpeg_utils.run_ffmpeg(args, timeout=3600, on_progress=_cb, total_seconds=total)
    except FFmpegError as exc:
        if watermark:
            log.warning("Mux failed with watermark, retrying without it: %s", exc.stderr[-300:])
            _final_mux(video, audio, music, total, out_path, subtitles, None,
                       music_volume, progress, fps)
            return
        raise


# --------------------------------------------------------------------------
# Job state
# --------------------------------------------------------------------------
def _save_scene_states(job_id: int, states: dict[str, Any]) -> None:
    try:
        execute("UPDATE render_jobs SET scene_states = ? WHERE id = ?",
                (json.dumps(states, ensure_ascii=False), job_id))
    except Exception:  # noqa: BLE001 - progress bookkeeping must never break a render
        log.debug("could not persist scene states", exc_info=True)


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------
def render_project(project: dict[str, Any], job_id: int,
                   options: dict[str, Any] | None = None,
                   progress: Callable[[str, int, str], None] | None = None) -> dict[str, Any]:
    options = options or {}
    project_id = int(project["id"])
    aspect = options.get("aspect_ratio") or project["aspect_ratio"]
    resolution = options.get("resolution") or project["resolution"]
    size = output_size(aspect, resolution)
    fps = _fps(options)
    burn_subs = bool(options.get("burn_subtitles", get_setting("burn_subtitles", True)))
    add_music = bool(options.get("add_music", True))
    add_intro_outro = bool(options.get("add_intro_outro", get_setting("add_intro_outro", True)))
    watermark = options.get("watermark_text")
    music_volume = float(get_setting("music_volume", 0.10) or 0.10)
    crf = int(get_setting("render_crf", 20) or 20)

    ffmpeg_utils.require_ffmpeg()

    work = TEMP_DIR / f"render_{job_id:05d}"
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)

    execute("UPDATE render_jobs SET options_json = ? WHERE id = ?",
            (json.dumps(options, ensure_ascii=False), job_id))

    _p(progress, "prepare", 1, "Checking narration and visuals…")
    prepare_project(project, progress, options)

    scenes = query_all("SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,))
    if not scenes:
        raise RenderError("No scenes to render.")

    retry_scene_no = options.get("retry_scene")
    if retry_scene_no:
        for stale in _scene_cache_dir(project_id).glob(f"scene_{int(retry_scene_no):03d}_*.mp4"):
            stale.unlink(missing_ok=True)

    segments, total = build_plan(scenes, include_intro=add_intro_outro,
                                 include_outro=add_intro_outro)
    execute("UPDATE render_jobs SET total_duration = ? WHERE id = ?", (total, job_id))
    _p(progress, "prepare", 6,
       f"Planned {len(scenes)} scenes · {total / 60:.1f} min at {fps} fps")

    video_dir = project_dir(project_id) / "video"
    video_dir.mkdir(parents=True, exist_ok=True)
    output_path = video_dir / f"docuflow_{project_id:04d}_{resolution}_{fps}fps_{job_id}.mp4"

    states: dict[str, Any] = {}
    items: list[dict[str, Any]] = []
    failures: list[str] = []
    scene_total = max(1, len(scenes))

    try:
        # ---- intro / outro cards ---------------------------------------
        for segment in segments:
            if segment["kind"] == "intro":
                _p(progress, "segments", 8, "Building intro title card…")
                card = visual_engine.generate_title_card(project, "intro")
                clip = motion.render_image_shot(
                    card, INTRO_SECONDS, size, fps, "in",
                    ["grain", "vignette"], work / "intro.mp4", crf,
                )
                segment["path"] = clip
                states["intro"] = {"state": "rendered", "duration": INTRO_SECONDS}
            elif segment["kind"] == "outro":
                _p(progress, "segments", 66, "Building outro card…")
                card = visual_engine.generate_title_card(project, "outro")
                clip = motion.render_image_shot(
                    card, OUTRO_SECONDS, size, fps, "out",
                    ["grain", "vignette"], work / "outro.mp4", crf,
                )
                segment["path"] = clip
                states["outro"] = {"state": "rendered", "duration": OUTRO_SECONDS}

        # ---- scenes ----------------------------------------------------
        for index, segment in enumerate(seg for seg in segments if seg["kind"] == "scene"):
            scene = segment["scene"]
            scene_no = int(scene["scene_no"])
            pct = 10 + int(54 * index / scene_total)
            _p(progress, "segments", pct,
               f"Scene {scene_no}/{scene_total}: {str(scene.get('title'))[:44]}")
            try:
                result = _render_scene(project, scene, float(segment["duration"]), size,
                                       fps, work, crf, progress, pct)
                segment["path"] = result["path"]
                states[f"scene_{scene_no}"] = {
                    "state": "cached" if result["cached"] else "rendered",
                    "duration": round(float(segment["duration"]), 2),
                    "path": str(result["path"]),
                }
                items.append({
                    "path": result["path"], "start": float(segment["start"]),
                    "duration": float(segment["duration"]),
                })
            except Exception as exc:  # noqa: BLE001 - one scene must not kill the report
                message = str(exc)
                failures.append(f"Scene {scene_no}: {message}")
                states[f"scene_{scene_no}"] = {"state": "failed", "error": message[:600]}
                log.error("Scene %s failed: %s", scene_no, exc, exc_info=True)
            _save_scene_states(job_id, states)

        if failures:
            _save_scene_states(job_id, states)
            raise RenderError(
                "Rendering stopped because some scenes could not be produced. "
                "Successful scenes are cached - fix the cause and retry.",
                failures,
            )

        # ---- video assembly --------------------------------------------
        scene_segments = [s for s in segments if s.get("path")]
        _p(progress, "transitions", 70, "Crossfading scenes…")
        concat_path = work / "concat.mp4"
        _crossfade_video(scene_segments, concat_path, fps, progress, (70, 84))

        # ---- audio assembly --------------------------------------------
        _p(progress, "audio", 85, "Placing narration on the timeline…")
        audio_path = _assemble_audio(items, total, work / "narration.m4a")

        # ---- subtitles --------------------------------------------------
        subs_path: Path | None = None
        if burn_subs:
            subs_path = subtitle_engine.ass_for_render(
                project, include_intro=add_intro_outro
            )

        # ---- music ------------------------------------------------------
        music_path: Path | None = None
        if add_music:
            moods = sorted({s.get("music_mood") or "dramatic" for s in scenes})
            music_engine.assign_music(project)
            music_path = music_engine.pick_bed_for_project(project_id, moods[0])

        # ---- mux --------------------------------------------------------
        _p(progress, "mux", 88, "Finalising MP4 (music, subtitles, loudness)…")
        _final_mux(concat_path, audio_path, music_path, total, output_path,
                   subs_path, watermark, music_volume, progress, fps)

        # ---- validation -------------------------------------------------
        _p(progress, "validate", 98, "Validating the finished MP4…")
        report = validate.validate_mp4(
            output_path, expected_seconds=total, expected_size=size
        )
        execute("UPDATE render_jobs SET validation = ? WHERE id = ?",
                (json.dumps(report, ensure_ascii=False), job_id))
        if not report["ok"]:
            raise RenderError(
                "The rendered file did not pass validation: " + ", ".join(report["failures"]),
                [f"{c['name']}: {c['detail']}" for c in report["checks"] if not c["ok"]],
            )

        _save_scene_states(job_id, states)
        _p(progress, "done", 100, "Export complete and validated")

        return {
            "path": str(output_path),
            "duration": report["duration"],
            "width": report["width"],
            "height": report["height"],
            "size_bytes": report["size_bytes"],
            "segments": len(scene_segments),
            "fps": fps,
            "validation": report,
            "scene_states": states,
            "music": str(music_path) if music_path else None,
            "subtitles_burned": bool(subs_path),
            "total": round(total, 2),
            "timeline": format_timeline(scene_segments),
        }
    finally:
        if not options.get("keep_temp"):
            shutil.rmtree(work, ignore_errors=True)


def retry_scene(project: dict[str, Any], job_id: int, scene_no: int,
                progress: Callable[[str, int, str], None] | None = None) -> dict[str, Any]:
    """Force one scene to be re-rendered (used by the editor's retry button)."""
    scenes = query_all("SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no",
                       (int(project["id"]),))
    scene = next((s for s in scenes if int(s["scene_no"]) == int(scene_no)), None)
    if not scene:
        raise RenderError(f"Scene {scene_no} does not exist")
    work = TEMP_DIR / f"retry_{job_id:05d}_{int(scene_no):03d}"
    work.mkdir(parents=True, exist_ok=True)
    size = output_size(project["aspect_ratio"], project["resolution"])
    cache_dir = _scene_cache_dir(int(project["id"]))
    for stale in cache_dir.glob(f"scene_{int(scene_no):03d}_*.mp4"):
        stale.unlink(missing_ok=True)
    result = _render_scene(project, scene, scene_duration(scene), size,
                           _fps({}), work, 20, progress, 50)
    shutil.rmtree(work, ignore_errors=True)
    log_activity(f"Scene {scene_no} re-rendered", "render", int(project["id"]))
    return {"scene_no": scene_no, "path": str(result["path"]),
            "duration": result["duration"], "cached": result["cached"]}
