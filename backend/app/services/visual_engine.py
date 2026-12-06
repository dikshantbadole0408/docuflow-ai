"""Visual library.

Three sources of scene imagery, in order of preference:
  1. user uploads (already assigned - never overwritten silently)
  2. Wikimedia Commons (free, keyless, licence recorded per file)
  3. procedural title cards rendered locally with Pillow (always available)

Whatever the source, the licence/credit is stored with the asset so the Video
Editor can show attribution.
"""
from __future__ import annotations

import html
import json
import os
import random
import re
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..core.config import FONTS_DIR, TEMP_DIR, project_dir
from ..core.db import execute, get_setting, log_activity, query_all, query_one, utcnow
from ..core.logging import get_logger
from . import visual_planner, visual_providers

log = get_logger(__name__)

USER_AGENT = "DocuFlowAI/1.0 (local documentary production tool)"
WIKI_API = "https://commons.wikimedia.org/w/api.php"

PALETTES: dict[str, tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]] = {
    "Ancient History": ((18, 12, 8), (72, 50, 26), (214, 168, 96)),
    "Indian History": ((30, 12, 8), (110, 46, 24), (240, 176, 84)),
    "World History": ((14, 18, 24), (58, 66, 78), (196, 206, 214)),
    "Science": ((6, 14, 24), (16, 58, 84), (96, 210, 236)),
    "Technology": ((8, 10, 22), (26, 44, 82), (110, 190, 255)),
    "Mystery": ((10, 8, 16), (44, 30, 62), (176, 120, 220)),
    "Biography": ((20, 14, 10), (92, 62, 40), (232, 196, 148)),
    "Crime History": ((12, 10, 10), (56, 40, 38), (200, 96, 80)),
    "Geography": ((8, 18, 16), (26, 74, 62), (120, 220, 180)),
    "Space": ((4, 6, 18), (22, 30, 70), (130, 176, 255)),
    "Mythology": ((16, 10, 20), (74, 40, 70), (238, 186, 120)),
    "Educational": ((10, 12, 18), (36, 52, 72), (140, 200, 230)),
    "Custom": ((10, 12, 18), (40, 48, 66), (170, 190, 220)),
}

FONT_CANDIDATES = {
    "hi": [
        FONTS_DIR / "NotoSansDevanagari.ttf",
        Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"),
        Path("C:/Windows/Fonts/Nirmala.ttf"),
        Path("C:/Windows/Fonts/mangal.ttf"),
    ],
    "en": [
        FONTS_DIR / "NotoSans.ttf",
        FONTS_DIR / "NotoSerifDisplay.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
    ],
}


def resolve_font(language: str = "en") -> Path | None:
    for candidate in FONT_CANDIDATES.get(language, FONT_CANDIDATES["en"]):
        if candidate.exists():
            return candidate
    for candidate in FONT_CANDIDATES["en"]:
        if candidate.exists():
            return candidate
    return None


def _font(size: int, language: str = "en") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = resolve_font(language)
    if path:
        try:
            return ImageFont.truetype(str(path), size)
        except Exception:  # noqa: BLE001
            pass
    try:
        return ImageFont.load_default(size)
    except Exception:  # noqa: BLE001
        return ImageFont.load_default()


def output_size(aspect: str, resolution: str) -> tuple[int, int]:
    base = {"480p": 480, "720p": 720, "1080p": 1080}.get(resolution, 720)
    if aspect == "9:16":
        return (base, int(base * 16 / 9))
    if aspect == "1:1":
        return (base, base)
    return (int(base * 16 / 9), base)


# --------------------------------------------------------------------------
# Procedural imagery
# --------------------------------------------------------------------------
def _vertical_gradient(size: tuple[int, int], top: tuple[int, int, int],
                       bottom: tuple[int, int, int]) -> Image.Image:
    width, height = size
    base = Image.new("RGB", (1, height))
    for y in range(height):
        ratio = y / max(1, height - 1)
        base.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * ratio) for i in range(3)))
    return base.resize(size, Image.Resampling.BILINEAR)


def _radial_glow(size: tuple[int, int], center: tuple[int, int], radius: int,
                 color: tuple[int, int, int], strength: float = 0.55) -> Image.Image:
    width, height = size
    glow = Image.new("RGB", size, (0, 0, 0))
    draw = ImageDraw.Draw(glow)
    steps = 14
    for step in range(steps, 0, -1):
        ratio = step / steps
        r = int(radius * ratio)
        alpha = int(255 * strength * (1 - ratio) ** 1.7)
        draw.ellipse(
            [center[0] - r, center[1] - int(r * 0.75), center[0] + r, center[1] + int(r * 0.75)],
            fill=tuple(int(c * alpha / 255) for c in color),
        )
    return glow.filter(ImageFilter.GaussianBlur(radius // 6 or 8))


def _silhouette_layer(size: tuple[int, int], rng: random.Random, color: tuple[int, int, int],
                      horizon: float) -> Image.Image:
    width, height = size
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    y_base = int(height * horizon)
    points = [(0, height), (0, y_base)]
    x = 0
    while x < width:
        step = rng.randint(width // 14, width // 6)
        peak = y_base - rng.randint(int(height * 0.04), int(height * 0.22))
        points.append((x + step // 2, peak))
        points.append((min(width, x + step), y_base + rng.randint(-10, 20)))
        x += step
    points.extend([(width, y_base), (width, height)])
    draw.polygon(points, fill=(*color, 235))
    return layer.filter(ImageFilter.GaussianBlur(1.2))


def _stars(size: tuple[int, int], rng: random.Random, count: int = 260) -> Image.Image:
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    width, height = size
    for _ in range(count):
        x, y = rng.randint(0, width), rng.randint(0, height)
        r = rng.choice([0, 0, 0, 1, 1, 2])
        brightness = rng.randint(140, 255)
        draw.ellipse([x, y, x + r, y + r], fill=(brightness, brightness, brightness, rng.randint(90, 230)))
    return layer


def _vignette_mask(size: tuple[int, int], strength: float = 0.75) -> Image.Image:
    """L mask: 255 keeps the pixel, 0 blacks it out. Soft elliptical falloff."""
    width, height = size
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse(
        [-int(width * 0.22), -int(height * 0.28), int(width * 1.22), int(height * 1.28)],
        fill=255,
    )
    mask = mask.filter(ImageFilter.GaussianBlur(int(min(width, height) * 0.16)))
    return mask.point(lambda v: int(255 * (1 - strength) + v * strength))


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = (text or "").split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines[:4]


def generate_scene_image(project: dict[str, Any], scene: dict[str, Any], index: int,
                         size: tuple[int, int] | None = None, variant: int = 0) -> Path:
    size = size or output_size(project["aspect_ratio"], project["resolution"])
    width, height = size
    rng = random.Random(
        f"{project['id']}-{scene.get('scene_no', index)}-{variant}-{project['topic']}"
    )
    top, bottom, accent = PALETTES.get(project["category"], PALETTES["Custom"])

    image = _vertical_gradient(size, top, bottom)
    image = Image.blend(
        image,
        _radial_glow(size, (rng.randint(int(width * 0.2), int(width * 0.8)),
                            rng.randint(int(height * 0.2), int(height * 0.6))),
                     radius=int(width * 0.75), color=accent, strength=0.5),
        0.62,
    )

    if project["category"] in ("Space", "Science", "Technology"):
        image = Image.alpha_composite(image.convert("RGBA"), _stars(size, rng, 320)).convert("RGB")

    horizon = rng.uniform(0.62, 0.78)
    image = Image.alpha_composite(
        image.convert("RGBA"),
        _silhouette_layer(size, rng, tuple(int(c * 0.35) for c in bottom), horizon),
    ).convert("RGB")
    image = Image.alpha_composite(
        image.convert("RGBA"),
        _silhouette_layer(size, rng, tuple(int(c * 0.18) for c in top), horizon + 0.09),
    ).convert("RGB")

    # film grain, then vignette
    noise = Image.effect_noise(size, 14).convert("L")
    image = Image.blend(image, Image.merge("RGB", (noise, noise, noise)), 0.04)
    image = Image.composite(image, Image.new("RGB", size, (0, 0, 0)), _vignette_mask(size))

    # text overlay: chapter label + topic (kept subtle so the frame still reads as footage)
    language = project["language"]
    draw = ImageDraw.Draw(image, "RGBA")
    title_size = max(20, int(height * 0.045))
    small_size = max(14, int(height * 0.026))
    title_font = _font(title_size, language)
    small_font = _font(small_size, "en")

    label = (scene.get("title") or f"Scene {index}")[:70]
    lines = _wrap(draw, label, title_font, int(width * 0.7))
    y = int(height * 0.72)
    for line in lines:
        draw.text((int(width * 0.08), y), line, font=title_font, fill=(255, 255, 255, 232))
        y += int(title_size * 1.25)
    draw.text((int(width * 0.08), int(height * 0.88)), f"{project['topic']}"[:80],
              font=small_font, fill=(*accent, 210))
    draw.line([(int(width * 0.08), int(height * 0.70)), (int(width * 0.08) + int(width * 0.16), int(height * 0.70))],
              fill=(*accent, 235), width=max(2, int(height * 0.005)))

    directory = project_dir(int(project["id"])) / "images"
    directory.mkdir(parents=True, exist_ok=True)
    suffix = f"_shot_{variant:02d}" if variant else ""
    path = directory / f"scene_{int(scene.get('scene_no', index)):02d}{suffix}_generated.jpg"
    image.save(path, "JPEG", quality=90, optimize=True)
    return path


def generate_title_card(project: dict[str, Any], kind: str = "intro") -> Path:
    size = output_size(project["aspect_ratio"], project["resolution"])
    width, height = size
    rng = random.Random(f"{project['id']}-{kind}")
    top, bottom, accent = PALETTES.get(project["category"], PALETTES["Custom"])
    image = _vertical_gradient(size, top, bottom)
    image = Image.blend(
        image,
        _radial_glow(size, (width // 2, int(height * 0.45)), int(width * 0.8), accent, 0.55),
        0.6,
    )
    image = Image.blend(image, Image.merge("RGB", [Image.effect_noise(size, 12)] * 3), 0.03)
    draw = ImageDraw.Draw(image, "RGBA")
    language = project["language"]

    if kind == "intro":
        small = _font(max(16, int(height * 0.028)), "en")
        draw.text((width // 2, int(height * 0.34)), "DOCUFLOW AI PRESENTS",
                  font=small, fill=(*accent, 220), anchor="mm")
        title_font = _font(max(30, int(height * 0.085)), language)
        lines = _wrap(draw, project["title"], title_font, int(width * 0.8))
        y = int(height * 0.48)
        for line in lines:
            draw.text((width // 2, y), line, font=title_font, fill=(255, 255, 255, 245), anchor="mm")
            y += int(max(30, int(height * 0.085)) * 1.2)
        rule_y = y + int(height * 0.02)
        draw.line([(width // 2 - int(width * 0.12), rule_y), (width // 2 + int(width * 0.12), rule_y)],
                  fill=(*accent, 235), width=max(2, int(height * 0.005)))
        sub = _font(max(16, int(height * 0.03)), "en")
        draw.text((width // 2, rule_y + int(height * 0.06)), "A DOCUMENTARY",
                  font=sub, fill=(220, 224, 232, 220), anchor="mm")
    else:
        title_font = _font(max(26, int(height * 0.06)), language)
        lines = _wrap(draw,
                      "Thanks for watching" if language == "en" else "देखने के लिए धन्यवाद",
                      title_font, int(width * 0.8))
        y = int(height * 0.44)
        for line in lines:
            draw.text((width // 2, y), line, font=title_font, fill=(255, 255, 255, 240), anchor="mm")
            y += int(max(26, int(height * 0.06)) * 1.25)
        sub = _font(max(14, int(height * 0.024)), "en")
        draw.text((width // 2, int(height * 0.62)), "DocuFlow AI",
                  font=sub, fill=(*accent, 220), anchor="mm")

    directory = project_dir(int(project["id"])) / "images"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{kind}_card.jpg"
    image.save(path, "JPEG", quality=92, optimize=True)
    return path


# --------------------------------------------------------------------------
# Wikimedia Commons
# --------------------------------------------------------------------------
def _strip_html(value: str | None) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", value or "")).strip()


def wikimedia_search(query: str, limit: int = 6) -> list[dict[str, Any]]:
    params = {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": "6", "gsrlimit": limit,
        "prop": "imageinfo", "iiprop": "url|size|extmetadata", "iiurlwidth": "1680",
    }
    with httpx.Client(timeout=15.0, headers={"User-Agent": USER_AGENT}) as client:
        resp = client.get(WIKI_API, params=params)
        resp.raise_for_status()
        pages = resp.json().get("query", {}).get("pages", {})
    results: list[dict[str, Any]] = []
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        if not info.get("thumburl") and not info.get("url"):
            continue
        meta = info.get("extmetadata") or {}
        results.append({
            "title": page.get("title", "").replace("File:", ""),
            "url": info.get("thumburl") or info.get("url"),
            "page": info.get("descriptionurl"),
            "width": info.get("width"),
            "height": info.get("height"),
            "license": _strip_html((meta.get("LicenseShortName") or {}).get("value")) or "See Commons page",
            "artist": _strip_html((meta.get("Artist") or {}).get("value"))[:200] or "Unknown",
        })
    return results


def _download(url: str, destination: Path) -> Path:
    with httpx.Client(timeout=60.0, follow_redirects=True,
                      headers={"User-Agent": USER_AGENT}) as client:
        resp = client.get(url)
        resp.raise_for_status()
        destination.write_bytes(resp.content)
    return destination


def _record_asset(project_id: int, scene_id: int | None, kind: str, path: Path,
                  source: str, license_note: str, credit: str | None = None,
                  meta: dict[str, Any] | None = None) -> None:
    width = height = 0
    try:
        with Image.open(path) as img:
            width, height = img.size
    except Exception:  # noqa: BLE001
        from ..video_engine import ffmpeg_utils

        width, height = ffmpeg_utils.video_size(path)
    execute(
        "INSERT INTO media_assets(project_id, scene_id, kind, path, source, license, credit,"
        " width, height, meta_json, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (project_id, scene_id, kind, str(path), source, license_note, credit, width, height,
         json.dumps(meta or {}, ensure_ascii=False), utcnow()),
    )


def assign_visuals_legacy(project: dict[str, Any], scene_ids: list[int] | None = None,
                          strategy: str = "auto", force: bool = False) -> dict[str, Any]:
    project_id = int(project["id"])
    scenes = query_all("SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,))
    if scene_ids:
        wanted = set(scene_ids)
        scenes = [s for s in scenes if int(s["id"]) in wanted]
    if not scenes:
        raise RuntimeError("No scenes available. Generate the scene plan first.")

    use_stock = strategy in ("auto", "stock") and bool(get_setting("use_wikimedia", True))
    directory = project_dir(project_id) / "images"
    directory.mkdir(parents=True, exist_ok=True)

    stock = 0
    generated = 0
    kept = 0
    failures: list[str] = []

    for index, scene in enumerate(scenes, start=1):
        existing = scene.get("image_path")
        if existing and Path(existing).exists() and not force:
            kept += 1
            continue

        assigned: Path | None = None
        if use_stock:
            query = (scene.get("visual_prompt") or project["topic"]).split(",")[0]
            query = " ".join(query.split()[:8]) or project["topic"]
            try:
                for candidate in wikimedia_search(query, limit=4):
                    if not candidate["url"]:
                        continue
                    target = directory / f"scene_{int(scene['scene_no']):02d}_stock.jpg"
                    try:
                        _download(candidate["url"], target)
                        with Image.open(target) as img:
                            if min(img.size) < 500:
                                target.unlink(missing_ok=True)
                                continue
                        assigned = target
                        _record_asset(
                            project_id, int(scene["id"]), "image", target, "wikimedia",
                            f"{candidate['license']} (Wikimedia Commons)",
                            f"{candidate['artist']} - {candidate['page']}",
                        )
                        break
                    except Exception as exc:  # noqa: BLE001
                        log.debug("stock image rejected: %s", exc)
                        continue
            except Exception as exc:  # noqa: BLE001
                failures.append(f"Scene {scene['scene_no']}: stock search failed ({exc})")
                log.warning("Wikimedia search failed: %s", exc)

        if assigned is None:
            assigned = generate_scene_image(project, scene, index)
            _record_asset(project_id, int(scene["id"]), "image", assigned, "generated",
                          "Generated locally by DocuFlow AI - no third-party rights")
            generated += 1
        else:
            stock += 1

        execute(
            "UPDATE scenes SET image_path = ?, updated_at = ? WHERE id = ?",
            (str(assigned), utcnow(), int(scene["id"])),
        )

    execute(
        "UPDATE projects SET status = CASE WHEN status IN ('narrated','scenes_ready','scripted',"
        "'researched','draft') THEN 'visuals_ready' ELSE status END, updated_at = ? WHERE id = ?",
        (utcnow(), project_id),
    )
    log_activity(
        f"Visuals assigned - {stock} stock, {generated} generated, {kept} kept", "visuals", project_id,
    )
    return {
        "stock": stock,
        "generated": generated,
        "kept": kept,
        "failures": failures,
        "scenes": query_all(
            "SELECT s.id, s.scene_no, s.title, s.image_path, m.source, m.license, m.credit"
            " FROM scenes s LEFT JOIN media_assets m ON m.scene_id = s.id AND m.kind = 'image'"
            " WHERE s.project_id = ? GROUP BY s.id ORDER BY s.scene_no",
            (project_id,),
        ),
    }


def import_image(project: dict[str, Any], scene_id: int | None, source_file: Path,
                 source_name: str) -> dict[str, Any]:
    """Store a user-supplied image and assign it to a scene."""
    project_id = int(project["id"])
    directory = project_dir(project_id) / "images"
    directory.mkdir(parents=True, exist_ok=True)
    stem = utcnow().replace(":", "").replace("-", "")[:15]
    target = directory / f"user_{stem}.png"

    with Image.open(source_file) as img:
        img.convert("RGB").save(target, "PNG")

    _record_asset(project_id, scene_id, "image", target, "user",
                  "User supplied - rights confirmed by the uploader", source_name)
    if scene_id:
        execute(
            "UPDATE scenes SET image_path = ?, updated_at = ? WHERE id = ? AND project_id = ?",
            (str(target), utcnow(), scene_id, project_id),
        )
    return {"path": str(target), "scene_id": scene_id}


def import_video(project: dict[str, Any], scene_id: int | None, source_file: Path,
                 source_name: str) -> dict[str, Any]:
    """Store a user-supplied video clip for a scene (used as B-roll)."""
    project_id = int(project["id"])
    directory = project_dir(project_id) / "video"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"user_{utcnow().replace(':', '').replace('-', '')[:15]}{source_file.suffix.lower()}"
    target.write_bytes(source_file.read_bytes())
    _record_asset(project_id, scene_id, "video", target, "user",
                  "User supplied - rights confirmed by the uploader", source_name)
    return {"path": str(target), "scene_id": scene_id}


def visual_summary(project_id: int) -> dict[str, Any]:
    scenes = query_all(
        "SELECT s.id, s.scene_no, s.title, s.image_path, s.visual_prompt, s.shot_count,"
        " s.ken_burns, s.effects FROM scenes s WHERE s.project_id = ? ORDER BY s.scene_no",
        (project_id,),
    )
    for scene in scenes:
        scene["has_image"] = bool(scene.get("image_path") and Path(scene["image_path"]).exists())
        scene["shots"] = shots_for_scene(project_id, int(scene["id"]), scene)
        scene["shot_count_actual"] = len(scene["shots"])
    assets = query_all(
        "SELECT * FROM media_assets WHERE project_id = ? ORDER BY id DESC", (project_id,)
    )
    return {
        "scenes": scenes,
        "assets": assets,
        "assigned": len([s for s in scenes if s["has_image"]]),
        "total": len(scenes),
        "total_shots": sum(len(s["shots"]) for s in scenes),
        "wikimedia_enabled": bool(get_setting("use_wikimedia", True)),
        "providers": visual_providers.provider_status(),
        "motions": [
            {"value": key, "label": label}
            for key, label in __import__(
                "app.video_engine.motion", fromlist=["MOTION_LABELS"]
            ).MOTION_LABELS.items()
        ],
    }


# --------------------------------------------------------------------------
# Shot lists: more than one visual per scene
# --------------------------------------------------------------------------
def _image_ok(path: Path, minimum: int = 600) -> bool:
    """Reject tiny, corrupt or extreme-aspect images before they reach FFmpeg."""
    try:
        with Image.open(path) as img:
            width, height = img.size
            img.verify()
    except Exception:  # noqa: BLE001
        return False
    if min(width, height) < minimum:
        return False
    return max(width, height) / max(1, min(width, height)) <= 2.6


def _used_sources(project_id: int) -> set[str]:
    used: set[str] = set()
    for row in query_all("SELECT meta_json FROM media_assets WHERE project_id = ?", (project_id,)):
        try:
            meta = json.loads(row.get("meta_json") or "{}")
        except json.JSONDecodeError:
            continue
        for key in ("url", "page"):
            if meta.get(key):
                used.add(str(meta[key]))
    return used


def _insert_shot(project_id: int, scene_id: int, shot_no: int, path: Path, kind: str,
                 source: str, license_note: str, credit: str | None, prompt: str,
                 motion: str, effect: str | None, start: float, duration: float) -> None:
    execute(
        "INSERT INTO scene_shots(project_id, scene_id, shot_no, path, kind, source, license,"
        " credit, prompt, motion, effect, start_sec, duration_sec, created_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (project_id, scene_id, shot_no, str(path), kind, source, license_note, credit,
         prompt, motion, effect, round(start, 3), round(duration, 3), utcnow()),
    )


def shots_for_scene(project_id: int, scene_id: int,
                    scene: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Stored shot list, falling back to the scene's single legacy image."""
    rows = query_all(
        "SELECT * FROM scene_shots WHERE project_id = ? AND scene_id = ? ORDER BY shot_no",
        (project_id, scene_id),
    )
    rows = [row for row in rows if row.get("path") and Path(row["path"]).exists()]
    if rows:
        return rows
    source_scene = scene or query_one("SELECT * FROM scenes WHERE id = ?", (scene_id,))
    path = (source_scene or {}).get("image_path")
    if path and Path(path).exists():
        return [{
            "shot_no": 1, "path": path, "kind": "image", "source": "library",
            "license": "See project asset register", "credit": None,
            "motion": (source_scene or {}).get("ken_burns") or "in",
            "effect": None, "start_sec": 0.0, "duration_sec": 0.0,
        }]
    return []


def ensure_shots(project: dict[str, Any], scene: dict[str, Any],
                 size: tuple[int, int] | None = None) -> list[dict[str, Any]]:
    """Guarantee at least one usable visual for a scene (renderer safety net)."""
    project_id = int(project["id"])
    scene_id = int(scene["id"])
    shots = shots_for_scene(project_id, scene_id, scene)
    if shots:
        return shots
    path = generate_scene_image(project, scene, int(scene.get("scene_no") or 1), size)
    _record_asset(project_id, scene_id, "image", path, "generated",
                  "Generated locally by DocuFlow AI - no third-party rights",
                  meta={"fallback": True})
    execute(
        "UPDATE scenes SET image_path = ?, shot_count = 1, updated_at = ? WHERE id = ?",
        (str(path), utcnow(), scene_id),
    )
    _insert_shot(project_id, scene_id, 1, path, "image", "generated",
                 "Generated locally by DocuFlow AI", None,
                 (scene.get("visual_prompt") or "")[:400], "in", None, 0.0, 0.0)
    return shots_for_scene(project_id, scene_id, scene)


def assign_visuals(project: dict[str, Any], scene_ids: list[int] | None = None,
                   strategy: str = "auto", force: bool = False,
                   multi_shot: bool | None = None) -> dict[str, Any]:
    """Assign a shot list per scene from free providers, then local art.

    Each shot is a separate query so a scene never repeats one generic image, and
    every downloaded asset keeps its source, licence and credit.
    """
    project_id = int(project["id"])
    scenes = query_all("SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,))
    if scene_ids:
        wanted = set(scene_ids)
        scenes = [scene for scene in scenes if int(scene["id"]) in wanted]
    if not scenes:
        raise RuntimeError("No scenes available. Generate the scene plan first.")

    use_stock = strategy in ("auto", "stock")
    allow_ai = strategy == "ai"
    multi = bool(get_setting("multi_shot", True)) if multi_shot is None else multi_shot
    base_effects = get_setting("scene_effects", ["grain", "vignette"]) or []
    used = _used_sources(project_id)

    stock = 0
    generated = 0
    kept = 0
    failures: list[str] = []
    size = output_size(project["aspect_ratio"], project["resolution"])

    for index, scene in enumerate(scenes, start=1):
        scene_no = int(scene["scene_no"])
        existing = shots_for_scene(project_id, int(scene["id"]), scene)
        if existing and not force:
            kept += 1
            continue

        plan = visual_planner.plan_shots(project, scene, multi_shot=multi)
        execute("DELETE FROM scene_shots WHERE scene_id = ?", (int(scene["id"]),))

        chosen: list[Path] = []
        for shot in plan:
            assigned: Path | None = None
            provider: dict[str, Any] | None = None
            if use_stock:
                # Progressively looser queries: stock search is AND-based, so a
                # too-specific query legitimately returns nothing.
                queries = [shot["query"]]
                for fallback in (project.get("topic"),
                                 f"{project.get('topic', '')} {project.get('category', '')}".strip(),
                                 "documentary landscape"):
                    if fallback and fallback not in queries:
                        queries.append(fallback)

                candidates: list[Any] = []
                for query in queries:
                    try:
                        candidates = visual_providers.search_providers(
                            query, limit=6, allow_ai=allow_ai
                        )
                    except Exception as exc:  # noqa: BLE001
                        failures.append(f"Scene {scene_no}: provider error ({exc})")
                        candidates = []
                    if candidates:
                        break

                for candidate in candidates:
                    key = candidate.page or candidate.url or f"{candidate.source}:{shot['query']}"
                    if key in used:
                        continue
                    target = visual_providers.image_file_for(
                        project_id, scene_no, shot["shot_no"], candidate.source
                    )
                    try:
                        visual_providers.download(candidate, target)
                        if not _image_ok(target):
                            target.unlink(missing_ok=True)
                            continue
                    except Exception as exc:  # noqa: BLE001
                        log.debug("Rejected %s image: %s", candidate.source, exc)
                        target.unlink(missing_ok=True)
                        continue
                    assigned = target
                    provider = {
                        "source": candidate.source,
                        "license": candidate.license,
                        "credit": candidate.credit,
                        "meta": {"url": candidate.url, "page": candidate.page},
                    }
                    used.add(key)
                    break

            if assigned is None:
                assigned = generate_scene_image(
                    project, scene, index, size,
                    variant=shot["shot_no"] if len(plan) > 1 else 0,
                )
                provider = {
                    "source": "generated",
                    "license": "Generated locally by DocuFlow AI - no third-party rights",
                    "credit": None,
                    "meta": {"generated": True},
                }
                generated += 1
            else:
                stock += 1

            _insert_shot(
                project_id, int(scene["id"]), shot["shot_no"], assigned,
                "image", provider["source"], provider["license"], provider["credit"],
                shot["prompt"], shot["motion"], shot["effect"],
                shot["start"], shot["duration"],
            )
            _record_asset(
                project_id, int(scene["id"]), "image", assigned, provider["source"],
                provider["license"], provider["credit"], meta=provider["meta"],
            )
            chosen.append(assigned)

        execute(
            "UPDATE scenes SET image_path = ?, shot_count = ?, ken_burns = ?, effects = ?,"
            " updated_at = ? WHERE id = ?",
            (str(chosen[0]), len(chosen), plan[0]["motion"],
             json.dumps(base_effects), utcnow(), int(scene["id"])),
        )

    execute(
        "UPDATE projects SET status = CASE WHEN status IN ('narrated','scenes_ready','scripted',"
        "'researched','draft') THEN 'visuals_ready' ELSE status END, updated_at = ? WHERE id = ?",
        (utcnow(), project_id),
    )
    log_activity(
        f"Visuals assigned - {stock} stock, {generated} generated, {kept} scenes kept",
        "visuals", project_id,
    )
    return {
        "stock": stock,
        "generated": generated,
        "kept": kept,
        "failures": failures,
        "providers": visual_providers.provider_status(),
        "scenes": visual_summary(project_id)["scenes"],
    }


def set_scene_look(scene_id: int, motion: str | None = None, effects: list[str] | None = None,
                   transition: str | None = None, image_path: str | None = None) -> dict[str, Any]:
    """Editor action: change camera motion / atmosphere / transition for a scene."""
    scene = query_one("SELECT * FROM scenes WHERE id = ?", (scene_id,))
    if not scene:
        raise RuntimeError("Scene not found")
    fields: dict[str, Any] = {"updated_at": utcnow()}
    if motion:
        fields["ken_burns"] = motion
    if effects is not None:
        fields["effects"] = json.dumps(effects)
    if transition:
        fields["transition"] = transition
    if image_path:
        fields["image_path"] = image_path
    assignments = ", ".join(f"{key} = ?" for key in fields)
    execute(f"UPDATE scenes SET {assignments} WHERE id = ?", (*fields.values(), scene_id))

    if motion:
        first = query_one(
            "SELECT id FROM scene_shots WHERE scene_id = ? ORDER BY shot_no LIMIT 1", (scene_id,)
        )
        if first:
            execute("UPDATE scene_shots SET motion = ? WHERE id = ?", (motion, int(first["id"])))
    return query_one("SELECT * FROM scenes WHERE id = ?", (scene_id,)) or {}
