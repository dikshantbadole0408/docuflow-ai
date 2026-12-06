"""Thumbnail studio - 1280x720 YouTube thumbnails rendered with Pillow."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter

from ..core.config import THUMBNAILS_DIR, project_dir
from ..core.db import execute, log_activity, query_all, query_one, utcnow
from ..core.logging import get_logger
from ..core.utils import truncate
from . import visual_engine

log = get_logger(__name__)

THUMB_SIZE = (1280, 720)


def _hex(value: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    try:
        value = value.lstrip("#")
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except Exception:  # noqa: BLE001
        return fallback


def _fit_text(draw: ImageDraw.ImageDraw, text: str, language: str, max_width: int,
              max_height: int, start_size: int) -> tuple[Any, list[str]]:
    size = start_size
    while size > 24:
        font = visual_engine._font(size, language)
        lines = visual_engine._wrap(draw, text, font, max_width)
        total_height = len(lines) * int(size * 1.15)
        widest = max((draw.textlength(line, font=font) for line in lines), default=0)
        if total_height <= max_height and widest <= max_width:
            return font, lines
        size -= 4
    font = visual_engine._font(max(24, size), language)
    return font, visual_engine._wrap(draw, text, font, max_width)


def _background(project: dict[str, Any], background_path: str | None,
                use_scene_image: int | None) -> Image.Image:
    candidate: Path | None = None
    if background_path and Path(background_path).exists():
        candidate = Path(background_path)
    elif use_scene_image is not None:
        row = query_one(
            "SELECT image_path FROM scenes WHERE project_id = ? AND scene_no = ?",
            (int(project["id"]), use_scene_image),
        )
        if row and row.get("image_path") and Path(row["image_path"]).exists():
            candidate = Path(row["image_path"])
    if candidate is None:
        row = query_one(
            "SELECT image_path FROM scenes WHERE project_id = ? AND image_path IS NOT NULL"
            " ORDER BY scene_no LIMIT 1",
            (int(project["id"]),),
        )
        if row and Path(row["image_path"]).exists():
            candidate = Path(row["image_path"])

    if candidate:
        with Image.open(candidate) as img:
            image = img.convert("RGB")
            # cover-crop to 16:9
            ratio = max(THUMB_SIZE[0] / image.width, THUMB_SIZE[1] / image.height)
            resized = image.resize(
                (max(THUMB_SIZE[0], int(image.width * ratio)),
                 max(THUMB_SIZE[1], int(image.height * ratio))),
                Image.Resampling.LANCZOS,
            )
            left = (resized.width - THUMB_SIZE[0]) // 2
            top = (resized.height - THUMB_SIZE[1]) // 2
            return resized.crop((left, top, left + THUMB_SIZE[0], top + THUMB_SIZE[1]))

    scene = {"scene_no": 1, "title": project["title"]}
    path = visual_engine.generate_scene_image(project, scene, 1, THUMB_SIZE)
    with Image.open(path) as img:
        return img.convert("RGB")


def generate_thumbnail(project: dict[str, Any], options: dict[str, Any] | None = None) -> dict[str, Any]:
    options = options or {}
    project_id = int(project["id"])
    language = project["language"]
    text = options.get("text") or project["title"]
    subtext = options.get("subtext")
    if subtext is None:
        subtext = f"{project['duration_minutes']} MIN DOCUMENTARY"

    image = _background(project, options.get("background_path"), options.get("use_scene_image"))
    image = image.filter(ImageFilter.GaussianBlur(0.4))

    # cinematic darkening gradient from the bottom
    overlay = Image.new("L", THUMB_SIZE, 0)
    draw_overlay = ImageDraw.Draw(overlay)
    for y in range(THUMB_SIZE[1]):
        ratio = y / THUMB_SIZE[1]
        draw_overlay.line([(0, y), (THUMB_SIZE[0], y)], fill=int(215 * max(0.0, ratio - 0.18)))
    image = Image.composite(Image.new("RGB", THUMB_SIZE, (4, 6, 12)), image, overlay.point(
        lambda v: min(255, int(v * 1.35))))

    text_color = _hex(options.get("text_color", "#FFFFFF"), (255, 255, 255))
    accent = _hex(options.get("accent_color", "#F5B942"), (245, 185, 66))
    position = options.get("position", "bottom")
    font_size = int(options.get("font_size", 86))

    draw = ImageDraw.Draw(image, "RGBA")
    margin_x = 64
    max_width = THUMB_SIZE[0] - margin_x * 2
    max_height = int(THUMB_SIZE[1] * 0.52)
    font, lines = _fit_text(draw, text, language, max_width, max_height, font_size)
    line_height = int(font.size * 1.16) if hasattr(font, "size") else int(font_size * 1.16)
    block_height = len(lines) * line_height

    if position == "top":
        y = int(THUMB_SIZE[1] * 0.10)
    elif position == "center":
        y = (THUMB_SIZE[1] - block_height) // 2
    else:
        y = THUMB_SIZE[1] - block_height - 150

    # accent bar above the headline
    draw.rectangle([margin_x, y - 26, margin_x + 96, y - 16], fill=accent)
    for line in lines:
        draw.text((margin_x, y), line, font=font, fill=(*text_color, 255),
                  stroke_width=max(2, font_size // 26), stroke_fill=(0, 0, 0, 220))
        y += line_height

    if subtext:
        sub_font = visual_engine._font(34, "en")
        draw.text((margin_x, y + 14), subtext.upper(), font=sub_font, fill=(*accent, 240),
                  stroke_width=2, stroke_fill=(0, 0, 0, 200))

    directory = THUMBNAILS_DIR / f"project_{project_id:04d}"
    directory.mkdir(parents=True, exist_ok=True)
    stem = utcnow().replace(":", "").replace("-", "")[:15]
    png_path = directory / f"thumbnail_{stem}.png"
    jpg_path = directory / f"thumbnail_{stem}.jpg"
    image.save(png_path, "PNG", optimize=True)
    image.save(jpg_path, "JPEG", quality=92, optimize=True)

    style = {
        "font_size": font_size,
        "text_color": options.get("text_color", "#FFFFFF"),
        "accent_color": options.get("accent_color", "#F5B942"),
        "position": position,
        "background": str(options.get("background_path") or ""),
    }
    execute(
        "INSERT INTO thumbnails(project_id, path, png_path, text, subtext, background_path,"
        " style_json, created_at) VALUES(?,?,?,?,?,?,?,?)",
        (project_id, str(jpg_path), str(png_path), text, subtext or "",
         options.get("background_path"), json.dumps(style, ensure_ascii=False), utcnow()),
    )
    execute("UPDATE projects SET thumbnail_path = ?, updated_at = ? WHERE id = ?",
            (str(jpg_path), utcnow(), project_id))
    log_activity("Thumbnail rendered", "thumbnail", project_id)

    return {
        "path": str(jpg_path),
        "png_path": str(png_path),
        "width": THUMB_SIZE[0],
        "height": THUMB_SIZE[1],
        "text": text,
        "subtext": subtext,
    }


def latest_thumbnail(project_id: int) -> dict[str, Any] | None:
    return query_one(
        "SELECT * FROM thumbnails WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project_id,)
    )


def history(project_id: int) -> list[dict[str, Any]]:
    rows = query_all(
        "SELECT * FROM thumbnails WHERE project_id = ? ORDER BY id DESC", (project_id,)
    )
    return [{**row, "exists": Path(row["path"]).exists()} for row in rows]
