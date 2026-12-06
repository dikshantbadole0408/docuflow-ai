"""Cinematic motion, atmosphere and motion graphics for scene clips.

Everything here is rendered by FFmpeg/Pillow into actual pixels; nothing is a
preview-only effect.

Motion
    in / out / push / pull / drift  - Ken Burns zoom (zoompan)
    pan_left / pan_right / up / down - animated crop over a 20% overscan
Atmosphere
    grain, vignette, warm, cool, letterbox (filter chain)
    leak, fog, dust (Pillow-generated alpha overlays composited per frame)
Motion graphics
    lower thirds, chapter headings, date/year callouts - alpha PNGs faded in
    and out with `overlay` + `fade:alpha=1`
"""
from __future__ import annotations

import random
from pathlib import Path
from typing import Any, Iterable

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..core.logging import get_logger
from . import ffmpeg_utils

log = get_logger(__name__)

MOTIONS = ("in", "out", "pan_left", "pan_right", "up", "down", "push", "pull", "drift")
MOTION_LABELS = {
    "in": "Slow zoom in",
    "out": "Slow zoom out",
    "pan_left": "Pan left",
    "pan_right": "Pan right",
    "up": "Tilt up",
    "down": "Tilt down",
    "push": "Camera push-in",
    "pull": "Camera pull-out",
    "drift": "Diagonal drift",
}
EFFECTS = ("grain", "vignette", "warm", "cool", "letterbox", "leak", "fog", "dust")
EFFECT_LABELS = {
    "grain": "Film grain",
    "vignette": "Vignette",
    "warm": "Warm grade",
    "cool": "Cool grade",
    "letterbox": "Cinematic bars",
    "leak": "Light leak",
    "fog": "Fog",
    "dust": "Dust particles",
}
PILLOW_EFFECTS = ("leak", "fog", "dust")


# --------------------------------------------------------------------------
# Motion
# --------------------------------------------------------------------------
def motion_filter(size: tuple[int, int], fps: int, duration: float, motion: str) -> str:
    width, height = size
    duration = max(0.8, float(duration))
    frames = max(2, int(round(duration * fps)))
    motion = motion if motion in MOTIONS else "in"

    if motion in ("pan_left", "pan_right", "up", "down"):
        over_w = int(width * 1.2) // 2 * 2
        over_h = int(height * 1.2) // 2 * 2
        base = (
            f"scale={over_w}:{over_h}:force_original_aspect_ratio=increase,"
            f"crop={over_w}:{over_h}"
        )
        progress = f"min(t/{duration:.3f}\\,1)"
        if motion == "pan_right":
            x_expr, y_expr = f"(iw-ow)*{progress}", "(ih-oh)/2"
        elif motion == "pan_left":
            x_expr, y_expr = f"(iw-ow)*(1-{progress})", "(ih-oh)/2"
        elif motion == "down":
            x_expr, y_expr = "(iw-ow)/2", f"(ih-oh)*{progress}"
        else:
            x_expr, y_expr = "(iw-ow)/2", f"(ih-oh)*(1-{progress})"
        return (
            f"{base},crop={width}:{height}:x='{x_expr}':y='{y_expr}',"
            f"setsar=1,fps={fps},format=yuv420p"
        )

    if motion == "out":
        zoom = f"max(1.16-0.16*on/{frames},1.0)"
    elif motion == "push":
        zoom = f"min(1+0.24*on/{frames},1.24)"
    elif motion == "pull":
        zoom = f"max(1.24-0.24*on/{frames},1.0)"
    elif motion == "drift":
        zoom = f"min(1.02+0.14*on/{frames},1.16)"
    else:
        zoom = f"min(1+0.16*on/{frames},1.16)"

    if motion == "drift":
        x_expr = f"(iw-iw/zoom)*(0.45+0.12*on/{frames})"
        y_expr = f"(ih-ih/zoom)*(0.5-0.1*on/{frames})"
    else:
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"

    return (
        f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,"
        f"crop={width * 2}:{height * 2},"
        f"zoompan=z='{zoom}':x='{x_expr}':y='{y_expr}':d=1:s={width}x{height}:fps={fps},"
        f"setsar=1,format=yuv420p"
    )


def effect_filter(effects: Iterable[str]) -> str:
    """Filter-chain fragment for the non-Pillow atmosphere effects."""
    parts: list[str] = []
    for effect in effects:
        if effect == "grain":
            parts.append("noise=alls=7:allf=t+u")
        elif effect == "vignette":
            parts.append("vignette=PI/4.6")
        elif effect == "warm":
            parts.append("colorbalance=rs=.05:gs=.015:bs=-.035,eq=saturation=1.05")
        elif effect == "cool":
            parts.append("colorbalance=rs=-.04:bs=.06,eq=saturation=1.02")
        elif effect == "letterbox":
            bar = "ih*0.055"
            parts.append(f"drawbox=x=0:y=0:w=iw:h={bar}:color=black@1:t=fill")
            parts.append(f"drawbox=x=0:y=ih-{bar}:w=iw:h={bar}:color=black@1:t=fill")
    return ",".join(parts)


# --------------------------------------------------------------------------
# Pillow helpers
# --------------------------------------------------------------------------
def _font(size: int, language: str = "en") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    from ..services.visual_engine import _font as engine_font

    return engine_font(size, language)


def _accent(project: dict[str, Any]) -> tuple[int, int, int]:
    from ..services.visual_engine import PALETTES

    return PALETTES.get(project.get("category", ""), PALETTES["Custom"])[2]


def atmosphere_overlay(kind: str, size: tuple[int, int], seed: int, out_path: Path) -> Path:
    """Generate a full-frame RGBA atmosphere plate (light leak / fog / dust)."""
    width, height = size
    rng = random.Random(f"{kind}-{seed}-{width}x{height}")
    plate = Image.new("RGBA", size, (0, 0, 0, 0))

    if kind == "leak":
        glow = Image.new("RGBA", size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(glow)
        center = (int(width * rng.uniform(0.72, 0.95)), int(-height * 0.1))
        radius = int(width * 0.55)
        for step in range(10, 0, -1):
            ratio = step / 10
            r = int(radius * ratio)
            alpha = int(46 * (1 - ratio) ** 1.5)
            draw.ellipse(
                [center[0] - r, center[1] - r, center[0] + r, center[1] + r],
                fill=(255, 196, 128, alpha),
            )
        plate = Image.alpha_composite(plate, glow.filter(ImageFilter.GaussianBlur(width // 14)))

    elif kind == "fog":
        band = Image.new("RGBA", size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(band)
        for _ in range(26):
            x = rng.randint(-width // 4, width)
            y = rng.randint(int(height * 0.45), height)
            rx = rng.randint(width // 8, width // 3)
            ry = rng.randint(height // 26, height // 12)
            draw.ellipse([x, y, x + rx, y + ry], fill=(226, 232, 240, rng.randint(8, 20)))
        plate = Image.alpha_composite(plate, band.filter(ImageFilter.GaussianBlur(width // 22)))

    elif kind == "dust":
        draw = ImageDraw.Draw(plate)
        for _ in range(240):
            x, y = rng.randint(0, width), rng.randint(0, height)
            r = rng.choice([0, 0, 1, 1, 2])
            alpha = rng.randint(28, 92)
            draw.ellipse([x, y, x + r, y + r], fill=(255, 246, 226, alpha))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    plate.save(out_path, "PNG")
    return out_path


def lower_third(title: str, subtitle: str, size: tuple[int, int], accent: tuple[int, int, int],
                language: str, out_path: Path, variant: str = "title") -> Path:
    """Transparent lower-third / chapter / date graphic."""
    width, height = size
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    if variant == "date":
        big = _font(max(38, int(height * 0.16)), language)
        text = (title or "").strip()[:12]
        draw.text((int(width * 0.08), int(height * 0.18)), text, font=big,
                  fill=(255, 255, 255, 240))
        small = _font(max(14, int(height * 0.026)), "en")
        if subtitle:
            draw.text((int(width * 0.085), int(height * 0.18) + int(height * 0.17)),
                      subtitle[:60], font=small, fill=(*accent, 235))
        draw.line(
            [(int(width * 0.08), int(height * 0.18) + int(height * 0.205)),
             (int(width * 0.08) + int(width * 0.10), int(height * 0.18) + int(height * 0.205))],
            fill=(*accent, 235), width=max(2, int(height * 0.005)),
        )
    else:
        title_font = _font(max(20, int(height * 0.05)), language)
        sub_font = _font(max(13, int(height * 0.024)), "en")
        x = int(width * 0.055)
        y = int(height * 0.80)
        label = (title or "")[:60]
        text_w = draw.textlength(label, font=title_font)
        pad = max(10, int(height * 0.02))
        draw.rectangle(
            [x - pad, y - pad, x + text_w + pad, y + int(height * 0.055) + pad],
            fill=(8, 10, 14, 165),
        )
        draw.rectangle([x - pad, y - pad, x - pad + max(3, int(width * 0.004)),
                        y + int(height * 0.055) + pad], fill=(*accent, 255))
        draw.text((x, y), label, font=title_font, fill=(255, 255, 255, 245))
        if subtitle:
            draw.text((x, y + int(height * 0.065)), subtitle[:70], font=sub_font,
                      fill=(*accent, 225))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, "PNG")
    return out_path


def chapter_card(number: int, title: str, size: tuple[int, int],
                 accent: tuple[int, int, int], language: str, out_path: Path) -> Path:
    """Centered chapter heading used at the start of a chapter."""
    width, height = size
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, int(height * 0.36), width, int(height * 0.60)], fill=(6, 8, 12, 150))
    kicker = _font(max(14, int(height * 0.024)), "en")
    draw.text((width // 2, int(height * 0.41)), f"CHAPTER {number:02d}", font=kicker,
              fill=(*accent, 240), anchor="mm")
    title_font = _font(max(24, int(height * 0.058)), language)
    draw.text((width // 2, int(height * 0.50)), (title or "")[:48], font=title_font,
              fill=(255, 255, 255, 245), anchor="mm")
    draw.line([(width // 2 - int(width * 0.07), int(height * 0.555)),
               (width // 2 + int(width * 0.07), int(height * 0.555))],
              fill=(*accent, 230), width=max(2, int(height * 0.004)))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, "PNG")
    return out_path


# --------------------------------------------------------------------------
# Clip rendering
# --------------------------------------------------------------------------
def render_image_shot(image: Path, duration: float, size: tuple[int, int], fps: int,
                      motion: str, effects: list[str], out_path: Path,
                      crf: int = 20) -> Path:
    """Still image -> animated clip (video only, no audio)."""
    duration = max(0.8, round(duration, 3))
    chain = motion_filter(size, fps, duration, motion)
    fx = effect_filter(effects)
    if fx:
        chain = f"{chain},{fx}"
    ffmpeg_utils.run_ffmpeg([
        "-loop", "1", "-framerate", str(fps), "-t", f"{duration:.3f}", "-i", str(image),
        "-an", "-vf", chain,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-r", str(fps), "-g", str(fps * 2),
        str(out_path),
    ], timeout=900)
    if not out_path.exists() or out_path.stat().st_size < 2000:
        raise RuntimeError(f"Shot render produced no output for {image.name}")
    return out_path


def render_video_shot(clip: Path, duration: float, size: tuple[int, int], fps: int,
                      out_path: Path, crf: int = 20) -> Path:
    """User B-roll -> normalised clip (looped when short, trimmed when long)."""
    width, height = size
    duration = max(0.8, round(duration, 3))
    source_duration = ffmpeg_utils.probe_duration(clip)
    loop = ["-stream_loop", "-1"] if 0 < source_duration < duration else []
    chain = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},fps={fps},setsar=1,format=yuv420p"
    )
    ffmpeg_utils.run_ffmpeg([
        *loop, "-i", str(clip), "-t", f"{duration:.3f}",
        "-an", "-vf", chain,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-r", str(fps), str(out_path),
    ], timeout=900)
    return out_path


def concat_shots(shots: list[dict[str, Any]], out_path: Path, fps: int,
                 transition: str = "fade", overlap: float = 0.45) -> Path:
    """Join shot clips inside one scene (video only)."""
    if len(shots) == 1:
        ffmpeg_utils.run_ffmpeg(["-i", str(shots[0]["path"]), "-c", "copy", str(out_path)],
                                timeout=600)
        return out_path

    durations = [float(s["duration"]) for s in shots]
    args: list[str] = []
    for shot in shots:
        args += ["-i", str(shot["path"])]
    parts: list[str] = []
    prev = "0:v"
    for index in range(1, len(shots)):
        offset = sum(durations[:index]) - index * overlap
        out_label = f"vx{index}"
        parts.append(
            f"[{prev}][{index}:v]xfade=transition={transition}:duration={overlap}:"
            f"offset={max(0.0, offset):.3f}[{out_label}]"
        )
        prev = out_label
    args += [
        "-filter_complex", ";".join(parts), "-map", f"[{prev}]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(fps), str(out_path),
    ]
    ffmpeg_utils.run_ffmpeg(args, timeout=1200)
    return out_path


def finish_scene(video: Path, audio: Path | None, duration: float, size: tuple[int, int],
                 fps: int, out_path: Path, overlays: list[dict[str, Any]] | None = None,
                 crf: int = 20) -> Path:
    """Attach narration to the scene video and composite motion graphics."""
    duration = max(0.8, round(duration, 3))
    overlays = overlays or []
    args: list[str] = ["-i", str(video)]
    if audio and Path(audio).exists():
        args += ["-i", str(audio)]
    else:
        args += ["-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=r=48000:cl=mono"]

    for overlay in overlays:
        args += ["-loop", "1", "-framerate", str(fps), "-t", f"{duration:.3f}",
                 "-i", str(overlay["path"])]

    parts: list[str] = []
    v_label = "0:v"
    for index, overlay in enumerate(overlays, start=2):
        start = float(overlay.get("start", 0.0))
        end = min(duration, float(overlay.get("end", duration)))
        fade = max(0.2, float(overlay.get("fade", 0.7)))
        out_label = f"ov{index}"
        parts.append(
            f"[{index}:v]format=rgba,fade=t=in:st={start:.3f}:d={fade:.2f}:alpha=1,"
            f"fade=t=out:st={max(start, end - fade):.3f}:d={fade:.2f}:alpha=1[o{index}]"
        )
        parts.append(
            f"[{v_label}][o{index}]overlay=0:0:enable='between(t,{start:.3f},{end:.3f})'"
            f"[{out_label}]"
        )
        v_label = out_label

    parts.append(
        f"[1:a]aresample=48000,apad=pad_dur=3,atrim=0:{duration:.3f},asetpts=N/SR/TB[a]"
    )

    # With no overlays the video label is the raw input stream specifier;
    # wrapping it in brackets ("[0:v]") is invalid and made FFmpeg fail with
    # "Error opening output files: Invalid argument" on every plain scene.
    video_map = v_label if v_label == "0:v" else f"[{v_label}]"
    args += [
        "-filter_complex", ";".join(parts),
        "-map", video_map, "-map", "[a]",
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-r", str(fps), "-g", str(fps * 2),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-video_track_timescale", "90000",
        str(out_path),
    ]
    ffmpeg_utils.run_ffmpeg(args, timeout=1200)
    if not out_path.exists() or out_path.stat().st_size < 3000:
        raise RuntimeError("Scene assembly produced an empty file")
    return out_path


def pick_motion(scene_no: int, index: int, shot_count: int, requested: str | None = None) -> str:
    """Deterministic motion variety so consecutive shots never feel identical."""
    if requested and requested in MOTIONS:
        return requested
    if shot_count > 1:
        rotation = ("pan_right", "in", "pan_left", "push", "up", "out")
        return rotation[(scene_no + index) % len(rotation)]
    rotation = ("in", "out", "pan_right", "push", "pan_left", "pull")
    return rotation[(scene_no - 1) % len(rotation)]
