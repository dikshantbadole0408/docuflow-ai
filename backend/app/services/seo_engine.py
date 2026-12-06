"""YouTube SEO studio: titles, description, tags, chapters, pinned comment."""
from __future__ import annotations

import json
import re
from typing import Any

from ..ai_engine import llm
from ..core.db import execute, log_activity, query_all, query_one, utcnow
from ..core.logging import get_logger
from ..core.utils import truncate

log = get_logger(__name__)

STOPWORDS = {
    "the", "a", "an", "of", "and", "in", "on", "for", "to", "with", "from", "that",
    "this", "is", "was", "were", "at", "by", "as", "it", "its", "ka", "ki", "ke",
    "mein", "aur", "ek", "hai", "hain", "का", "की", "के", "में", "और", "एक", "है", "हैं",
}

TITLE_PATTERNS = {
    "en": [
        "{topic}: The Story You Were Never Told",
        "{topic} — What Really Happened",
        "The Untold History of {topic}",
        "{topic} Explained in {minutes} Minutes",
        "Why {topic} Still Matters Today",
        "{topic}: Evidence, Myths and the Truth",
    ],
    "hi": [
        "{topic}: वह कहानी जो आपको कभी नहीं बताई गई",
        "{topic} — असल में क्या हुआ?",
        "{topic} का अनसुना इतिहास",
        "{minutes} मिनट में समझें {topic}",
        "{topic}: साक्ष्य, मिथक और सच्चाई",
    ],
}

HOOKS = {
    "en": [
        "Some stories survive because they are repeated. Others survive because they are never fully told.",
        "This is the part of the record that rarely makes it into the summary.",
        "What follows is built from the sources, not from the legend.",
    ],
    "hi": [
        "कुछ कहानियाँ दोहराए जाने से बचती हैं, कुछ इसलिए कि वे कभी पूरी नहीं सुनाई जातीं।",
        "यह वह हिस्सा है जो अक्सर सारांश में नहीं आता।",
        "आगे जो है वह स्रोतों से बना है, किस्सों से नहीं।",
    ],
}

PINNED = {
    "en": "Which part of this story surprised you the most? Tell us in the comments — and if you want the sources for any claim, we list them in the description.",
    "hi": "इस कहानी का कौन-सा हिस्सा आपको सबसे चौंकाने वाला लगा? कमेंट में बताइए — और अगर आप किसी दावे के स्रोत चाहते हैं, तो वे विवरण में दिए गए हैं।",
}


def _keywords_from(text: str, limit: int = 20) -> list[str]:
    words = re.findall(r"[\w\u0900-\u097F]{3,}", (text or "").lower())
    seen: list[str] = []
    for word in words:
        if word in STOPWORDS or word in seen:
            continue
        seen.append(word)
        if len(seen) >= limit:
            break
    return seen


def _chapters(project_id: int, language: str, intro_offset: float) -> list[dict[str, str]]:
    scenes = query_all(
        "SELECT scene_no, title, start_sec FROM scenes WHERE project_id = ? ORDER BY scene_no",
        (project_id,),
    )
    chapters = []
    for scene in scenes:
        seconds = int(round(float(scene["start_sec"] or 0) + intro_offset))
        stamp = f"{seconds // 60:02d}:{seconds % 60:02d}"
        chapters.append({"time": stamp, "title": scene["title"]})
    return chapters


def generate_seo(project: dict[str, Any], use_llm: bool = True) -> dict[str, Any]:
    project_id = int(project["id"])
    language = project["language"]
    minutes = project["duration_minutes"]
    topic = project["topic"]

    script = query_one(
        "SELECT content, word_count FROM scripts WHERE project_id = ? ORDER BY id DESC LIMIT 1",
        (project_id,),
    )
    scenes = query_all(
        "SELECT title, narration FROM scenes WHERE project_id = ? ORDER BY scene_no", (project_id,)
    )

    title = ""
    description = ""
    tags: list[str] = []
    keywords: list[str] = []
    thumbnail_text = ""
    pinned = PINNED.get(language, PINNED["en"])

    if use_llm and llm.provider_state()["enabled"]:
        prompt = f"""Create YouTube metadata for a {minutes}-minute documentary.

Topic: {topic}
Category: {project['category']}
Language: {'Hindi' if language == 'hi' else 'English'}
Scene titles: {'; '.join(s['title'] for s in scenes[:15])}

Return ONLY JSON:
{{"title": "under 95 characters, curiosity driven, no clickbait lies",
  "description": "150-250 word description with a hook, what the viewer learns, and a line inviting comments",
  "tags": ["15-25 lowercase tags"],
  "thumbnail_text": "max 5 words",
  "pinned_comment": "one engaging question"}}"""
        data = llm.extract_json(llm.chat(prompt, system="You are a YouTube growth strategist. JSON only."))
        if isinstance(data, dict) and data.get("title"):
            title = str(data.get("title"))[:100]
            description = str(data.get("description") or "")
            tags = [str(t)[:60] for t in (data.get("tags") or [])][:25]
            thumbnail_text = str(data.get("thumbnail_text") or "")[:60]
            pinned = str(data.get("pinned_comment") or pinned)

    if not title:
        import random

        pattern = TITLE_PATTERNS.get(language, TITLE_PATTERNS["en"])[
            random.Random(f"{project_id}-{topic}").randrange(len(TITLE_PATTERNS.get(language, TITLE_PATTERNS["en"])))
        ]
        title = pattern.format(topic=topic, minutes=minutes)

    chapters = _chapters(project_id, language, 3.4)
    hashtags = " ".join(
        "#" + re.sub(r"[^\w\u0900-\u097F]", "", part.replace(" ", ""))
        for part in [*topic.split()[:3], project["category"].replace(" ", ""), "Documentary", "DocuFlow"]
        if part
    )
    hashtags = " ".join(hashtags.split()[:8])

    if not description:
        hook = HOOKS.get(language, HOOKS["en"])[0]
        if language == "hi":
            description = (
                f"{hook}\n\n"
                f"इस डॉक्यूमेंट्री में हम {topic} की पूरी कहानी देखेंगे — "
                f"शुरुआत से लेकर उन परिणामों तक जो आज भी मायने रखते हैं। "
                f"हर दावे के स्रोत विवरण में दिए गए हैं।\n\n"
                f"अध्याय:\n" + "\n".join(f"{c['time']} {c['title']}" for c in chapters)
                + f"\n\n{hashtags}\n\n"
                "निर्माण: DocuFlow AI\nसंगीत: स्थानीय रूप से निर्मित रॉयल्टी-फ्री बेड"
            )
        else:
            description = (
                f"{hook}\n\n"
                f"In this documentary we follow {topic} from its origins to the consequences that still "
                f"shape how we understand it today. Every factual claim is tied to a listed source.\n\n"
                f"Chapters:\n" + "\n".join(f"{c['time']} {c['title']}" for c in chapters)
                + f"\n\n{hashtags}\n\n"
                "Produced with DocuFlow AI\nMusic: locally synthesised royalty-free beds\n"
                "Sources are listed below."
            )

    sources = query_all(
        "SELECT title, url FROM research_sources WHERE project_id = ? LIMIT 12", (project_id,)
    )
    if sources and "Sources" not in description and "स्रोत" not in description:
        heading = "\n\nSources:\n" if language == "en" else "\n\nस्रोत:\n"
        description += heading + "\n".join(
            f"- {s['title']}: {s['url']}" for s in sources if s.get("url")
        )

    if not tags:
        base = _keywords_from(f"{topic} {project['category']}")
        tags = list(dict.fromkeys([
            *base,
            topic.lower(),
            f"{topic.lower()} documentary",
            "documentary",
            "history documentary" if "History" in project["category"] else "documentary explained",
            "hindi documentary" if language == "hi" else "english documentary",
            project["category"].lower(),
            "docuflow",
        ]))[:24]

    if not keywords:
        keywords = list(dict.fromkeys([*_keywords_from(topic, 10), *tags[:10]]))[:20]

    if not thumbnail_text:
        thumbnail_text = truncate(topic, 34, "") if language == "hi" else topic.title()[:38]

    now = utcnow()
    existing = query_one("SELECT id FROM seo_metadata WHERE project_id = ?", (project_id,))
    payload = (
        title, description, json.dumps(tags, ensure_ascii=False), hashtags,
        json.dumps(keywords, ensure_ascii=False), json.dumps(chapters, ensure_ascii=False),
        thumbnail_text, pinned, now,
    )
    if existing:
        execute(
            "UPDATE seo_metadata SET title=?, description=?, tags=?, hashtags=?, keywords=?,"
            " chapters=?, thumbnail_text=?, pinned_comment=?, updated_at=? WHERE project_id=?",
            (*payload, project_id),
        )
    else:
        execute(
            "INSERT INTO seo_metadata(project_id, title, description, tags, hashtags, keywords,"
            " chapters, thumbnail_text, pinned_comment, created_at, updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (project_id, *payload[:8], now, now),
        )
    log_activity("SEO metadata generated", "seo", project_id)
    return get_seo(project_id)


def get_seo(project_id: int) -> dict[str, Any]:
    row = query_one("SELECT * FROM seo_metadata WHERE project_id = ?", (project_id,))
    if not row:
        return {"exists": False}
    for field in ("tags", "keywords", "chapters"):
        try:
            row[field] = json.loads(row.get(field) or "[]")
        except json.JSONDecodeError:
            row[field] = []
    row["exists"] = True
    return row


def update_seo(project: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    project_id = int(project["id"])
    row = query_one("SELECT * FROM seo_metadata WHERE project_id = ?", (project_id,))
    if not row:
        generate_seo(project, use_llm=False)
        row = query_one("SELECT * FROM seo_metadata WHERE project_id = ?", (project_id,))
    if not row:
        raise RuntimeError("Could not create SEO metadata")

    fields: dict[str, Any] = {}
    for key in ("title", "description", "hashtags", "thumbnail_text", "pinned_comment"):
        if data.get(key) is not None:
            fields[key] = data[key]
    for key in ("tags", "keywords"):
        if data.get(key) is not None:
            fields[key] = json.dumps(data[key], ensure_ascii=False)
    if fields:
        fields["updated_at"] = utcnow()
        assignments = ", ".join(f"{k} = ?" for k in fields)
        execute(f"UPDATE seo_metadata SET {assignments} WHERE project_id = ?",
                (*fields.values(), project_id))
    return get_seo(project_id)
