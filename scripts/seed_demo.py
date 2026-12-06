"""Create a fully populated example project through the public HTTP API.

This is the "seed script" for a fresh installation: instead of writing rows into
SQLite behind the application's back, it calls the same endpoints the UI calls, so
the result is exactly what a person clicking through the studio would produce.

    python scripts/seed_demo.py                      # backend on http://127.0.0.1:8000
    python scripts/seed_demo.py --api http://host:8000 --language hi --minutes 5

It is safe to run twice: an existing project with the same title is reused instead
of duplicated. Nothing is rendered here — no FFmpeg, Blender or TTS is required.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_API = "http://127.0.0.1:8000"

SAMPLE: dict[str, Any] = {
    "title": "The History of Ancient Indian Architecture",
    "topic": "Temple architecture of ancient India, from rock-cut caves to the Nagara and Dravida styles",
    "language": "en",
    "duration_minutes": 5,
    "category": "Ancient History",
    "target_audience": "general audience",
    "tone": "Deep documentary",
    "narration_style": "Deep documentary",
    "script_complexity": "standard",
    "visual_style": "cinematic",
    "aspect_ratio": "16:9",
    "resolution": "720p",
}


def call(api: str, method: str, path: str, payload: dict[str, Any] | None = None,
         query: dict[str, Any] | None = None, timeout: int = 180) -> Any:
    url = api.rstrip("/") + path
    if query:
        url += "?" + urllib.parse.urlencode(query)
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        sys.exit(f"  x {method} {path} -> HTTP {exc.code}: {detail}")
    except urllib.error.URLError as exc:
        sys.exit(
            f"  x cannot reach {url} ({exc.reason}).\n"
            "    Start the backend first: cd backend && python -m uvicorn main:app --port 8000"
        )
    return {}


def find_existing(api: str, title: str) -> dict[str, Any] | None:
    listing = call(api, "GET", "/api/projects", query={"search": title, "limit": 200})
    for project in listing.get("items", []):
        if project.get("title") == title:
            return project
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed one example documentary project.")
    parser.add_argument("--api", default=DEFAULT_API, help=f"backend base URL (default {DEFAULT_API})")
    parser.add_argument("--language", choices=["en", "hi"], default=None, help="override the sample language")
    parser.add_argument("--minutes", type=int, default=None, help="override the target duration")
    parser.add_argument("--no-generate", action="store_true",
                        help="create the project only; do not run research, script and scenes")
    args = parser.parse_args()

    if call(args.api, "GET", "/api/health").get("status") != "ok":
        sys.exit(f"  x {args.api}/api/health is not healthy")

    sample = dict(SAMPLE)
    if args.language:
        sample["language"] = args.language
    if args.minutes:
        sample["duration_minutes"] = args.minutes

    project = find_existing(args.api, sample["title"])
    if project:
        print(f"  = reusing project #{project['id']}: {project['title']}")
    else:
        project = call(args.api, "POST", "/api/projects", sample)
        print(f"  + created project #{project['id']}: {project['title']}")

    project_id = project["id"]
    if args.no_generate:
        print("  . skipped generation (--no-generate)")
        return 0

    research = call(args.api, "POST", "/api/research/generate", {"refresh": False},
                    query={"project_id": project_id})
    print(f"  + research: {len(research.get('notes', []))} notes, "
          f"{len(research.get('sources', []))} sources")

    # Both endpoints wrap their payload: {exists, script} and {scenes, stats}.
    generated = call(args.api, "POST", "/api/scripts/generate",
                     {"regenerate": False, "use_llm": False}, query={"project_id": project_id})
    script = generated.get("script") or generated
    print(f"  + script: {script.get('word_count', 0)} words, "
          f"{script.get('estimated_seconds', 0)} s estimated narration")

    generated = call(args.api, "POST", "/api/scenes/generate", query={"project_id": project_id})
    scene_rows = generated.get("scenes") or []
    stats = generated.get("stats") or {}
    total = float(stats.get("total_duration")
                  or sum(float(scene.get("duration_sec") or 0) for scene in scene_rows))
    print(f"  + scenes: {len(scene_rows)} planned, {total:.0f} s total")

    print("\nDone. Next manual steps in the studio: narration (Piper), visuals, render.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
