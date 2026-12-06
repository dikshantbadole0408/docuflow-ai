"""Visual storytelling: read the narration, decide what the viewer should see.

The planner turns a scene's narration into a small shot list. Each shot gets its
own search query, cinematic prompt, camera motion and atmosphere effect, so a
20-second scene cuts between three related images instead of holding one still.

This module is pure logic (no network, no database) which makes it cheap to test.
"""
from __future__ import annotations

import re
from typing import Any

from ..core.timeline import scene_duration

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "of", "to", "in", "on", "at", "for", "with",
    "from", "by", "as", "is", "was", "were", "are", "be", "been", "being", "that",
    "this", "these", "those", "it", "its", "they", "them", "their", "he", "she",
    "his", "her", "you", "we", "our", "not", "no", "so", "if", "then", "than",
    "there", "here", "what", "which", "who", "whom", "when", "where", "how", "why",
    "all", "any", "each", "more", "most", "some", "such", "only", "own", "same",
    "too", "very", "can", "will", "would", "should", "could", "may", "might",
    "have", "has", "had", "do", "does", "did", "about", "into", "over", "after",
    "before", "between", "during", "under", "again", "once", "also", "just",
    "का", "के", "की", "में", "से", "को", "और", "है", "था", "थी", "थे", "यह", "वह",
    "एक", "पर", "लिए", "साथ", "जो", "कि", "हो", "गया", "गई", "ने", "नहीं",
    # Verbs and filler that ruin a stock-photo query.
    "understand", "happened", "becomes", "became", "built", "living", "possible",
    "made", "began", "called", "known", "used", "found", "left", "took", "came",
    "went", "make", "makes", "making", "given", "gave", "kept", "seems", "seemed",
    "remains", "remain", "means", "mean", "carried", "lines", "lined", "tells",
    "changed", "changes", "still", "matters", "today", "years", "centuries", "ago",
}

# Category -> the look we ask stock/AI providers for.
STYLE_DESCRIPTORS = {
    "Ancient History": "ancient ruins, excavated brickwork, archaeological site, golden light",
    "Indian History": "Indian heritage architecture, historical site, warm dusty light",
    "World History": "historical archive, period architecture, documentary photography",
    "Science": "laboratory instruments, macro detail, cool clinical light",
    "Technology": "modern machinery, circuitry, clean industrial light",
    "Mystery": "low light, shadowed corridor, atmospheric haze",
    "Biography": "archival portrait setting, personal objects, soft window light",
    "Crime History": "noir lighting, evidence detail, muted tones",
    "Geography": "aerial landscape, aerial terrain, natural light",
    "Space": "deep space, nebula, planetary horizon, cinematic astronomy",
    "Mythology": "temple sculpture, iconography, candlelit stone",
    "Educational": "clean explanatory scene, natural daylight",
    "Custom": "cinematic documentary photography",
}

# Shot "angles" keep consecutive images from looking like duplicates.
ANGLES = (
    "wide establishing shot",
    "close detail shot",
    "human-scale context shot",
    "aerial or elevated view",
    "texture and material detail",
)


def keywords(text: str, limit: int = 6) -> list[str]:
    """Extract the most distinctive words, proper nouns first."""
    tokens = re.findall(r"[\w\u0900-\u097F']+", text or "")
    proper: list[str] = []
    common: list[str] = []
    for token in tokens:
        lowered = token.lower().strip("'")
        if len(lowered) < 3 or lowered in STOPWORDS:
            continue
        if lowered.isdigit():
            continue
        if token[0].isupper():
            proper.append(token)
        else:
            common.append(lowered)
    seen: set[str] = set()
    ordered: list[str] = []
    # Document order first (reads like a subject), then any proper nouns missed.
    for token in tokens + proper:
        key = token.lower().strip("'")
        if len(key) < 3 or key in STOPWORDS or key.isdigit() or key in seen:
            continue
        seen.add(key)
        ordered.append(token.strip("',"))
        if len(ordered) >= limit:
            break
    return ordered


def scene_subject(project: dict[str, Any], scene: dict[str, Any]) -> str:
    """A short, meaningful subject: the project topic plus scene-specific nouns."""
    topic = (project.get("topic") or "documentary").strip()
    words = keywords(scene.get("narration") or "", 6)
    extra: list[str] = []
    for word in words:
        if word.lower() in topic.lower() or any(word.lower() in e.lower() for e in extra):
            continue
        if len(word) < 4:
            continue
        extra.append(word)
        if len(extra) >= 2:
            break
    return " ".join([topic, *extra]).strip()[:80]


def build_visual_prompt(project: dict[str, Any], scene: dict[str, Any],
                        shot_index: int = 0, shot_total: int = 1) -> str:
    """A cinematic, provider-ready prompt for one shot."""
    subject = scene_subject(project, scene)
    style = STYLE_DESCRIPTORS.get(project.get("category", "Custom"), STYLE_DESCRIPTORS["Custom"])
    angle = ANGLES[shot_index % len(ANGLES)]
    existing = (scene.get("visual_prompt") or "").strip()
    core = existing if existing and existing.lower() not in subject.lower() else ""
    mood = project.get("tone") or "documentary"
    parts = [f"{angle} of {subject}"]
    if core:
        parts.append(core)
    parts.append(style)
    parts.append(f"{mood} tone, realistic, cinematic 16:9 composition, historically plausible")
    return ". ".join(parts) + ". No text, no watermark."


def search_query(project: dict[str, Any], scene: dict[str, Any], shot_index: int = 0) -> str:
    """Short query tuned for stock providers (long prompts return zero hits).

    Stock APIs use AND search, so filler words like "understand" or "happened"
    wipe out otherwise good matches. Each shot gets the topic plus a *different*
    distinctive word from the narration, which also keeps shots visually varied.
    """
    topic = (project.get("topic") or "history").strip()
    topic_lower = topic.lower()
    words = [
        word for word in keywords(scene.get("narration") or "", 10)
        if word.lower() not in topic_lower and len(word) > 3
    ]
    if not words:
        return topic[:80]
    # Spread keywords across shots instead of always using the first one.
    extra = words[shot_index % len(words)]
    return f"{topic} {extra}"[:80]


def plan_shot_count(scene: dict[str, Any], multi_shot: bool = True) -> int:
    if not multi_shot:
        return 1
    duration = scene_duration(scene)
    if duration >= 24:
        return 3
    if duration >= 13:
        return 2
    return 1


def atmosphere_effect(project: dict[str, Any], scene_no: int, shot_index: int) -> str | None:
    category = project.get("category", "Custom")
    rotation = {
        "Ancient History": ("dust", "leak"),
        "Indian History": ("leak", "dust"),
        "World History": ("fog", "leak"),
        "Mystery": ("fog", "dust"),
        "Space": ("dust", None),
        "Science": (None, "leak"),
        "Geography": ("fog", None),
        "Mythology": ("dust", "leak"),
    }.get(category, ("leak", None))
    return rotation[(scene_no + shot_index) % len(rotation)]


def plan_shots(project: dict[str, Any], scene: dict[str, Any],
               multi_shot: bool = True, overlap: float = 0.45) -> list[dict[str, Any]]:
    """Split a scene into timed shots with prompts, motion and effects."""
    count = plan_shot_count(scene, multi_shot)
    total = scene_duration(scene)
    # Crossfades inside the scene shorten the sum, so pad each shot to compensate.
    per_shot = (total + overlap * (count - 1)) / count
    shots: list[dict[str, Any]] = []
    cursor = 0.0
    for index in range(count):
        motion = (
            ("pan_right", "in", "pan_left", "push")[(int(scene.get("scene_no", 1)) + index) % 4]
            if count > 1 else ("in", "out", "pan_right", "push")[int(scene.get("scene_no", 1)) % 4]
        )
        shots.append({
            "shot_no": index + 1,
            "prompt": build_visual_prompt(project, scene, index, count),
            "query": search_query(project, scene, index),
            "motion": scene.get("ken_burns") if index == 0 and scene.get("ken_burns") else motion,
            "effect": atmosphere_effect(project, int(scene.get("scene_no", 1)), index),
            "start": round(cursor, 3),
            "duration": round(per_shot, 3),
        })
        cursor += per_shot - overlap
    return shots


YEAR_RE = re.compile(r"\b(1[0-9]{3}|20[0-9]{2})\b")


def graphics_for_scene(project: dict[str, Any], scene: dict[str, Any],
                       include_title: bool = True, include_date: bool = True) -> dict[str, Any]:
    """Motion-graphic content: chapter/lower-third title and a year callout."""
    narration = scene.get("narration") or ""
    year = None
    if include_date:
        match = YEAR_RE.search(narration)
        if match:
            year = match.group(1)
    title = (scene.get("title") or "").strip()
    return {
        "title": title[:60] if include_title and title else None,
        "subtitle": project.get("topic", "")[:70],
        "date": year,
        "date_label": "The year that matters" if year else None,
    }
