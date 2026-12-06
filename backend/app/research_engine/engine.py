"""Research engine.

Design rule: DocuFlow AI does not invent facts or references. This module only
stores claims that came back from a real source (Wikipedia/Wikimedia APIs, both
free and keyless). Everything generated locally is stored as clearly-labelled
*planning guidance* with confidence "planning", never as a verified fact.
"""
from __future__ import annotations

import re
from typing import Any

import httpx

from ..core.db import execute, get_setting, log_activity, query_all, query_one, utcnow
from ..core.logging import get_logger

log = get_logger(__name__)

USER_AGENT = "DocuFlowAI/1.0 (local documentary production tool)"
TIMEOUT = 12.0
YEAR_RE = re.compile(r"\b(1[0-9]{3}|20[0-2][0-9])\b")


def _wiki_lang(project_language: str) -> str:
    return "hi" if project_language == "hi" else "en"


def _search_titles(topic: str, lang: str, limit: int = 3) -> list[str]:
    params = {
        "action": "query", "list": "search", "srsearch": topic,
        "srlimit": limit, "format": "json", "srprop": "",
    }
    url = f"https://{lang}.wikipedia.org/w/api.php"
    with httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
    return [item["title"] for item in data.get("query", {}).get("search", [])]


def _page_extract(title: str, lang: str) -> dict[str, Any] | None:
    params = {
        "action": "query", "prop": "extracts|info", "explaintext": 1,
        "exintro": 0, "redirects": 1, "inprop": "url",
        "titles": title, "format": "json", "exchars": 6000,
    }
    url = f"https://{lang}.wikipedia.org/w/api.php"
    with httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        pages = resp.json().get("query", {}).get("pages", {})
    for _, page in pages.items():
        extract = (page.get("extract") or "").strip()
        if not extract or page.get("missing") is not None:
            continue
        return {
            "title": page.get("title") or title,
            "url": page.get("fullurl")
            or f"https://{lang}.wikipedia.org/wiki/{title.replace(' ', '_')}",
            "extract": extract,
        }
    return None


def _sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text or " ").strip()
    parts = re.split(r"(?<=[.!?।])\s+", text)
    return [p.strip() for p in parts if len(p.strip()) > 40]


def _category_angles(project: dict[str, Any], lang: str) -> list[tuple[str, str]]:
    """Planning prompts. Not facts; labelled as planning guidance."""
    topic = project["topic"]
    category = project["category"]
    if lang == "hi":
        return [
            ("शोध की दिशा", f"{topic} की पुष्टि योग्य समय-रेखा बनाएँ: कौन-सी घटनाएँ किस वर्ष हुईं और किस स्रोत में दर्ज हैं?"),
            ("संदर्भ", f"{category} श्रेणी में {topic} को उस युग की राजनीति, अर्थव्यवस्था और समाज के साथ जोड़कर देखें।"),
            ("विरोधाभास", f"{topic} पर मिलने वाले विरोधाभासी दावों को अलग सूची में रखें और प्रत्येक के लिए दो स्वतंत्र स्रोत खोजें।"),
            ("दृश्य सामग्री", f"{topic} के लिए सार्वजनिक डोमेन तस्वीरें, नक्शे और अभिलेखीय दस्तावेज़ खोजें (विकिमीडिया कॉमन्स)।"),
            ("इंसानी पहलू", f"{topic} से जुड़े व्यक्तियों के प्रामाणिक उद्धरण या गवाहियाँ खोजें; अनुमान न लगाएँ।"),
            ("कहानी की संरचना", "शुरुआत (आकर्षण), मध्य (साक्ष्य और मोड़), अंत (विरासत और खुला सवाल) — तीन भागों में योजना बनाएँ।"),
        ]
    return [
        ("Research direction", f"Build a verifiable timeline for {topic}: which events happened in which year, and which source records each one?"),
        ("Context", f"Place {topic} inside the politics, economy and society of its era rather than treating it in isolation."),
        ("Contradictions", f"List the competing claims about {topic} separately, and find two independent sources for each before using it."),
        ("Visual sources", f"Collect public-domain photographs, maps and archival documents about {topic} (Wikimedia Commons is a good starting point)."),
        ("Human element", f"Look for authentic quotes or testimony from people connected to {topic}. Do not paraphrase into invented quotes."),
        ("Story structure", "Plan three movements: a hook that raises a question, a middle that weighs evidence, an ending that frames legacy and leaves an honest question open."),
    ]


def _checklist(project: dict[str, Any], facts: list[dict[str, Any]], lang: str) -> list[str]:
    items: list[str] = []
    if lang == "hi":
        items.append("हर वर्ष/तिथि को दूसरे स्वतंत्र स्रोत से मिलाएँ।")
        items.append("प्रत्यक्ष उद्धरण को मूल दस्तावेज़ में जाँचें, दूसरे लेख से नहीं।")
        items.append("तस्वीरों का लाइसेंस और श्रेय (credit) दर्ज करें।")
        items.append("विरोधाभासी दावों को वीडियो में अनिश्चितता के साथ प्रस्तुत करें।")
        items.append("संख्याओं को उनके मूल संदर्भ में रखें, केवल आँकड़ा न दिखाएँ।")
    else:
        items.append("Cross-check every year and date against a second independent source.")
        items.append("Verify direct quotes against the primary document, not another article.")
        items.append("Record the licence and credit for every image you use.")
        items.append("Present contested claims as contested, not as settled fact.")
        items.append("Keep numbers in their original context instead of dropping bare statistics.")
    if facts:
        label = f"{len(facts)} sourced statements are attached to this project." if lang == "en" \
            else f"इस प्रोजेक्ट से {len(facts)} स्रोत-समर्थित कथन जुड़े हैं।"
        items.insert(0, label)
    else:
        items.insert(0, "No live sources were retrieved - run research with an internet connection before publishing."
                     if lang == "en" else
                     "कोई लाइव स्रोत नहीं मिला - प्रकाशन से पहले इंटरनेट कनेक्शन के साथ शोध दोबारा चलाएँ।")
    return items


def generate_research(project: dict[str, Any], refresh: bool = False) -> dict[str, Any]:
    """Collect research notes + sources for a project. Safe to run offline."""
    project_id = int(project["id"])
    lang = _wiki_lang(project["language"])
    topic = project["topic"]
    language = project["language"]

    if refresh:
        execute("DELETE FROM research_notes WHERE project_id = ?", (project_id,))
        execute("DELETE FROM research_sources WHERE project_id = ?", (project_id,))

    existing = query_one(
        "SELECT COUNT(*) AS c FROM research_notes WHERE project_id = ?", (project_id,)
    )
    if existing and existing["c"] and not refresh:
        return get_research(project_id)

    now = utcnow()
    sources: list[dict[str, Any]] = []
    overview_notes: list[tuple[str, str, str]] = []  # heading, body, confidence
    facts: list[dict[str, Any]] = []

    use_wikipedia = bool(get_setting("wikipedia_enabled", True))
    if use_wikipedia:
        try:
            titles = _search_titles(topic, lang)
            if not titles and lang != "en":
                titles = _search_titles(topic, "en")
            for title in titles:
                page = _page_extract(title, lang)
                if not page and lang != "en":
                    page = _page_extract(title, "en")
                if not page:
                    continue
                url = page["url"]
                sources.append({
                    "title": page["title"],
                    "url": url,
                    "publisher": "Wikipedia" if lang == "en" else "विकिपीडिया",
                    "license_note": "CC BY-SA 4.0 - summarised and attributed",
                })
                extract = page["extract"]
                paragraphs = [p.strip() for p in extract.split("\n") if len(p.strip()) > 80]
                for paragraph in paragraphs[:3]:
                    overview_notes.append((page["title"], paragraph[:1400], "source-backed"))
                for sentence in _sentences(extract):
                    if YEAR_RE.search(sentence) or re.search(r"\d", sentence):
                        facts.append({
                            "sentence": sentence[:400],
                            "source_title": page["title"],
                            "source_url": url,
                            "year": (YEAR_RE.search(sentence).group(1) if YEAR_RE.search(sentence) else None),
                        })
                if len(sources) >= 3:
                    break
        except Exception as exc:  # noqa: BLE001 - offline is a normal state
            log.warning("Wikipedia research failed: %s", exc)

    # persist sources
    for source in sources:
        execute(
            "INSERT INTO research_sources(project_id, title, url, publisher, license_note, accessed_at)"
            " VALUES(?,?,?,?,?,?)",
            (project_id, source["title"], source["url"], source["publisher"],
             source["license_note"], now),
        )

    # overview notes (real content)
    for heading, body, confidence in overview_notes:
        execute(
            "INSERT INTO research_notes(project_id, kind, heading, body, confidence, created_at)"
            " VALUES(?,?,?,?,?,?)",
            (project_id, "overview", heading, body, confidence, now),
        )

    # dated facts -> notes + timeline
    seen: set[str] = set()
    dated: list[dict[str, Any]] = []
    for fact in facts:
        sentence = fact["sentence"]
        if sentence in seen:
            continue
        seen.add(sentence)
        execute(
            "INSERT INTO research_notes(project_id, kind, heading, body, confidence, created_at)"
            " VALUES(?,?,?,?,?,?)",
            (project_id, "fact", fact["source_title"], sentence, "source-backed", now),
        )
        if fact["year"]:
            dated.append(fact)
        if len(seen) >= 14:
            break

    dated.sort(key=lambda f: f["year"] or "")
    for fact in dated[:10]:
        execute(
            "INSERT INTO research_notes(project_id, kind, heading, body, confidence, created_at)"
            " VALUES(?,?,?,?,?,?)",
            (project_id, "timeline", f"{fact['year']}", fact["sentence"], "source-backed", now),
        )

    # planning guidance (explicitly not facts)
    for heading, body in _category_angles(project, language):
        execute(
            "INSERT INTO research_notes(project_id, kind, heading, body, confidence, created_at)"
            " VALUES(?,?,?,?,?,?)",
            (project_id, "angle", heading, body, "planning", now),
        )

    for item in _checklist(project, facts, language):
        execute(
            "INSERT INTO research_notes(project_id, kind, heading, body, confidence, created_at)"
            " VALUES(?,?,?,?,?,?)",
            (project_id, "checklist", "Fact verification checklist" if language == "en" else "तथ्य जाँच सूची",
             item, "planning", now),
        )

    if sources:
        execute(
            "UPDATE projects SET status = CASE WHEN status = 'draft' THEN 'researched' ELSE status END,"
            " updated_at = ? WHERE id = ?",
            (now, project_id),
        )
        log_activity(
            f"Research collected for '{project['title']}' ({len(sources)} sources)",
            "research", project_id,
        )
    else:
        log_activity(
            f"Research planning notes created for '{project['title']}' (no live sources reachable)",
            "research", project_id,
        )

    return get_research(project_id)


def get_research(project_id: int) -> dict[str, Any]:
    notes = query_all(
        "SELECT * FROM research_notes WHERE project_id = ? ORDER BY id", (project_id,)
    )
    sources = query_all(
        "SELECT * FROM research_sources WHERE project_id = ? ORDER BY id", (project_id,)
    )
    grouped: dict[str, list[dict[str, Any]]] = {}
    for note in notes:
        grouped.setdefault(note["kind"], []).append(note)
    facts = [n for n in notes if n["kind"] == "fact"]
    return {
        "notes": notes,
        "sources": sources,
        "groups": grouped,
        "fact_count": len(facts),
        "source_count": len(sources),
        "checklist": [n["body"] for n in notes if n["kind"] == "checklist"],
        "has_live_sources": len(sources) > 0,
    }


def collect_facts(project_id: int, limit: int = 12) -> list[dict[str, Any]]:
    """Sentences that are safe to quote into the script (with their source)."""
    rows = query_all(
        "SELECT n.body, n.heading, s.url FROM research_notes n "
        "LEFT JOIN research_sources s ON s.project_id = n.project_id AND s.title = n.heading "
        "WHERE n.project_id = ? AND n.kind = 'fact' AND n.confidence = 'source-backed' "
        "ORDER BY n.id LIMIT ?",
        (project_id, limit),
    )
    return [{"sentence": r["body"], "source_title": r["heading"], "source_url": r["url"]} for r in rows]
