"""Script writer.

Two paths:
1. LLM provider configured and reachable -> ask it for structured scenes.
2. Otherwise -> the deterministic documentary writer in `text_bank`.

Both paths return the same scene structure, so every later module is identical.
A scene is a dict:
    {title, narration, visual_prompt, music_mood, transition, source_refs, duration_sec}
"""
from __future__ import annotations

import random
import re
from typing import Any

from ..core.config import WORDS_PER_MINUTE
from ..core.db import log_activity, query_one, utcnow, execute
from ..core.logging import get_logger
from ..core.utils import clamp, truncate, word_count
from ..research_engine.engine import collect_facts
from . import llm
from .text_bank import (
    MIDDLE_ORDER,
    SCENE_TYPE_IMAGE,
    SCENE_TYPE_MUSIC,
    chapter_title,
    sentences,
)

log = get_logger(__name__)

SCENE_MARKER = re.compile(r"^\[SCENE\s+(\d+)\]\s*(.*)$", re.MULTILINE)


# --------------------------------------------------------------------------
# Planning
# --------------------------------------------------------------------------
def _scene_count(duration_minutes: int) -> int:
    return int(clamp(round(duration_minutes * 2.4), 6, 40))


def _target_words(duration_minutes: int, language: str) -> int:
    wpm = WORDS_PER_MINUTE.get(language, 142)
    return int(duration_minutes * 60 * 0.90) * wpm // 60


def _scene_types(count: int) -> list[str]:
    types = ["hook"]
    middle = count - 2
    for i in range(middle):
        types.append(MIDDLE_ORDER[i % len(MIDDLE_ORDER)])
    types.append("conclusion")
    return types


class _Picker:
    """Deterministic sentence picker that avoids immediate repeats."""

    def __init__(self, language: str, seed: int):
        self.language = language
        self.rng = random.Random(seed)
        self.used: dict[str, list[str]] = {}

    def take(self, kind: str, count: int = 1) -> list[str]:
        pool = list(sentences(self.language, kind))
        already = self.used.setdefault(kind, [])
        fresh = [s for s in pool if s not in already]
        if len(fresh) < count:
            # recycle, but shuffle so the order changes
            already.clear()
            self.rng.shuffle(pool)
            fresh = pool
        self.rng.shuffle(fresh)
        chosen = fresh[:count]
        already.extend(chosen)
        return chosen


def _fill(template: str, project: dict[str, Any]) -> str:
    return (
        template.replace("{topic}", project["topic"])
        .replace("{category}", project["category"].lower())
        .replace("{audience}", project.get("target_audience", "general audience"))
    )


def _fact_sentence(fact: dict[str, Any], language: str) -> str:
    body = fact["sentence"].strip()
    if not body.endswith((".", "!", "?", "।")):
        body += "।" if language == "hi" else "."
    source = fact.get("source_title") or ("स्रोत" if language == "hi" else "the source")
    if language == "hi":
        return f"{source} में दर्ज विवरण इस प्रकार है: {body}"
    return f"The record in {source} puts it this way: {body}"


# --------------------------------------------------------------------------
# Template writer
# --------------------------------------------------------------------------
def _build_scene(
    project: dict[str, Any],
    scene_type: str,
    target_words: int,
    picker: _Picker,
    facts: list[dict[str, Any]],
    index: int,
) -> dict[str, Any]:
    language = project["language"]
    narration_parts: list[str] = []

    # opener sentences for this chapter type
    opener = _fill(picker.take(scene_type, 2)[0], project)
    narration_parts.append(opener)

    # a sourced fact every other scene (only when real sources exist)
    if facts and index % 2 == 0:
        fact = facts[(index // 2) % len(facts)]
        narration_parts.append(_fact_sentence(fact, language))

    # pad with elaboration + chapter sentences until the word budget is met
    guard = 0
    while word_count(" ".join(narration_parts)) < target_words and guard < 24:
        guard += 1
        kind = scene_type if guard % 2 else "elaboration"
        candidate = _fill(picker.take(kind, 1)[0], project)
        narration_parts.append(candidate)

    narration = " ".join(narration_parts).strip()

    # trim if we overshot badly
    if word_count(narration) > target_words * 1.25:
        keep: list[str] = []
        for part in narration_parts:
            if word_count(" ".join(keep + [part])) > target_words * 1.1:
                break
            keep.append(part)
        narration = " ".join(keep).strip()

    title = chapter_title(language, scene_type)
    if index > 0 and index < len(MIDDLE_ORDER) + 1 and language == "en":
        title = f"{title}"

    visual_prompt = (
        f"{SCENE_TYPE_IMAGE.get(scene_type, 'cinematic documentary shot')}, "
        f"about {project['topic']}, {project['category']}, {project['visual_style']} style, "
        "16:9, no text, no watermark"
    )
    refs = [facts[(index // 2) % len(facts)]] if facts and index % 2 == 0 else []
    source_refs = [
        {"title": r.get("source_title"), "url": r.get("source_url")} for r in refs
    ]

    return {
        "title": title,
        "narration": narration,
        "visual_prompt": visual_prompt,
        "music_mood": SCENE_TYPE_MUSIC.get(scene_type, "dramatic"),
        "transition": "fade" if index % 3 else "fadeblack",
        "source_refs": source_refs,
        "scene_type": scene_type,
    }


def generate_template_scenes(project: dict[str, Any], seed: int | None = None) -> list[dict[str, Any]]:
    language = project["language"]
    count = _scene_count(int(project["duration_minutes"]))
    total_words = _target_words(int(project["duration_minutes"]), language)
    per_scene = max(35, total_words // count)

    seed_value = seed if seed is not None else random.randint(1, 10**6)
    picker = _Picker(language, seed_value)
    facts = collect_facts(int(project["id"]))
    types = _scene_types(count)

    scenes: list[dict[str, Any]] = []
    for index, scene_type in enumerate(types):
        scenes.append(
            _build_scene(project, scene_type, per_scene, picker, facts, index)
        )
    return scenes


# --------------------------------------------------------------------------
# LLM writer
# --------------------------------------------------------------------------
def _generate_llm_scenes(project: dict[str, Any], facts: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    language_name = "Hindi (Devanagari script)" if project["language"] == "hi" else "English"
    count = _scene_count(int(project["duration_minutes"]))
    total_words = _target_words(int(project["duration_minutes"]), project["language"])
    per_scene = max(35, total_words // count)
    research_block = "\n".join(
        f"- {f['sentence']} (source: {f.get('source_title')})" for f in facts[:10]
    ) or "- (no verified sources retrieved; keep claims general and never invent specifics)"

    prompt = f"""Write a documentary narration plan for a {project['duration_minutes']}-minute YouTube documentary.

Topic: {project['topic']}
Working title: {project['title']}
Category: {project['category']}
Narration style: {project['narration_style']}
Tone: {project['tone']}
Audience: {project['target_audience']}
Language: {language_name}

Verified research notes (the ONLY specific facts you may state):
{research_block}

Requirements:
- Exactly {count} scenes.
- Each scene narration MUST be about {per_scene} words ({int(per_scene*0.8)}-{int(per_scene*1.25)}).
- Scene 1 is a cold-open hook that raises a question. Last scene is a conclusion.
- Never invent dates, names, numbers or quotations that are not in the research notes.
- Write flowing spoken narration only: no headings, no stage directions, no markdown.

Return ONLY valid JSON in this exact shape:
[{{"title": "short scene title", "narration": "spoken text", "visual_prompt": "english description of the ideal background image", "music_mood": "dramatic|historical|mystery|educational|emotional|ambient", "scene_type": "hook|background|investigation|turning_point|human_element|evidence|impact|legacy|conclusion"}}]
"""
    raw = llm.chat(prompt, system="You are a meticulous documentary scriptwriter. Output JSON only.",
                   temperature=0.8, max_tokens=max(1500, per_scene * count * 2))
    data = llm.extract_json(raw)
    if not isinstance(data, list) or len(data) < 3:
        return None

    scenes: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            return None
        narration = str(item.get("narration") or "").strip()
        title = str(item.get("title") or "Scene").strip()
        if len(narration) < 20:
            return None
        scenes.append({
            "title": title[:200],
            "narration": narration,
            "visual_prompt": str(item.get("visual_prompt") or "").strip()
            or f"Cinematic documentary shot about {project['topic']}, no text",
            "music_mood": str(item.get("music_mood") or "dramatic"),
            "transition": "fade",
            "source_refs": [],
            "scene_type": str(item.get("scene_type") or "background"),
        })

    words = sum(word_count(s["narration"]) for s in scenes)
    if words < total_words * 0.45:
        log.warning("LLM script too short (%s words vs %s target); using template writer", words, total_words)
        return None
    return scenes


# --------------------------------------------------------------------------
# Script text <-> scenes
# --------------------------------------------------------------------------
def format_script_text(project: dict[str, Any], scenes: list[dict[str, Any]]) -> str:
    language = project["language"]
    header = (
        f"DOCUFLOW AI SCRIPT\n"
        f"Title: {project['title']}\n"
        f"Topic: {project['topic']}\n"
        f"Language: {'Hindi' if language == 'hi' else 'English'}\n"
        f"Target duration: {project['duration_minutes']} minutes\n"
        f"Category: {project['category']} | Style: {project['narration_style']}\n"
        + "-" * 60
    )
    blocks = [header]
    for index, scene in enumerate(scenes, start=1):
        blocks.append(f"[SCENE {index}] {scene['title']}\n{scene['narration']}".rstrip())

    all_refs: list[str] = []
    for scene in scenes:
        for ref in scene.get("source_refs") or []:
            url = ref.get("url")
            title = ref.get("title")
            label = f"{title} — {url}" if url else str(title)
            if label and label not in all_refs:
                all_refs.append(label)
    if all_refs:
        blocks.append("SOURCES\n" + "\n".join(f"- {r}" for r in all_refs))
    return "\n\n".join(blocks) + "\n"


def parse_script_text(content: str) -> list[dict[str, Any]]:
    matches = list(SCENE_MARKER.finditer(content or ""))
    scenes: list[dict[str, Any]] = []
    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        body = content[start:end]
        # strip a trailing SOURCES block from the last scene
        sources_idx = body.find("\nSOURCES")
        if sources_idx != -1:
            body = body[:sources_idx]
        narration = " ".join(
            line.strip() for line in body.splitlines() if line.strip()
        ).strip()
        if not narration:
            continue
        scenes.append({
            "title": (match.group(2) or f"Scene {i + 1}").strip()[:200],
            "narration": narration,
            "visual_prompt": "",
            "music_mood": "dramatic",
            "transition": "fade",
            "source_refs": [],
        })
    return scenes


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------
def generate_script(project: dict[str, Any], regenerate: bool = False, seed: int | None = None,
                    use_llm: bool = True) -> dict[str, Any]:
    project_id = int(project["id"])
    facts = collect_facts(project_id)

    existing = query_one("SELECT * FROM scripts WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project_id,))
    if existing and not regenerate:
        return {"script": existing, "scenes": [], "provider": existing["provider"], "reused": True}

    provider = "template"
    scenes: list[dict[str, Any]] | None = None
    if use_llm and llm.provider_state()["enabled"]:
        scenes = _generate_llm_scenes(project, facts)
        if scenes:
            provider = f"llm:{llm.provider_state()['provider']}"
    if not scenes:
        scenes = generate_template_scenes(project, seed=seed)

    content = format_script_text(project, scenes)
    words = word_count(" ".join(s["narration"] for s in scenes))
    wpm = WORDS_PER_MINUTE.get(project["language"], 142)
    seconds = int(words / wpm * 60)
    now = utcnow()

    if existing:
        execute(
            "UPDATE scripts SET language=?, content=?, word_count=?, estimated_seconds=?,"
            " provider=?, updated_at=? WHERE id=?",
            (project["language"], content, words, seconds, provider, now, existing["id"]),
        )
        script_id = existing["id"]
    else:
        script_id = execute(
            "INSERT INTO scripts(project_id, language, content, word_count, estimated_seconds,"
            " provider, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?)",
            (project_id, project["language"], content, words, seconds, provider, now, now),
        )

    execute(
        "UPDATE projects SET status = CASE WHEN status IN ('draft','researched') THEN 'scripted' ELSE status END,"
        " updated_at = ? WHERE id = ?",
        (now, project_id),
    )
    log_activity(
        f"Script generated for '{project['title']}' - {len(scenes)} scenes, {words} words",
        "script", project_id,
    )
    script = query_one("SELECT * FROM scripts WHERE id = ?", (script_id,))
    return {"script": script, "scenes": scenes, "provider": provider, "reused": False}


def rewrite_scene(project: dict[str, Any], narration: str, instruction: str = "rewrite",
                  seed: int | None = None) -> str:
    """Rewrite / expand / shorten a single scene's narration."""
    language = project["language"]
    picker = _Picker(language, seed if seed is not None else random.randint(1, 10**6))

    if instruction == "shorten":
        parts = re.split(r"(?<=[.!?।])\s+", narration.strip())
        keep = parts[: max(2, int(len(parts) * 0.6))]
        return " ".join(keep).strip()

    if instruction == "expand":
        extra = _fill(picker.take("elaboration", 2)[0], project)
        extra2 = _fill(picker.take("background", 1)[0], project)
        return f"{narration.strip()} {extra} {extra2}".strip()

    # rewrite: keep length roughly similar but new sentences
    target = max(35, word_count(narration))
    parts: list[str] = []
    guard = 0
    while word_count(" ".join(parts)) < target and guard < 20:
        guard += 1
        kind = "elaboration" if guard % 2 else "investigation"
        parts.append(_fill(picker.take(kind, 1)[0], project))
    return " ".join(parts).strip() or narration


def script_summary(project_id: int) -> dict[str, Any]:
    script = query_one("SELECT * FROM scripts WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project_id,))
    if not script:
        return {"exists": False}
    return {
        "exists": True,
        "id": script["id"],
        "word_count": script["word_count"],
        "estimated_seconds": script["estimated_seconds"],
        "provider": script["provider"],
        "preview": truncate(script["content"], 400),
        "updated_at": script["updated_at"],
    }
