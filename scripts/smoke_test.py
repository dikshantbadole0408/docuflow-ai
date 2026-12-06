#!/usr/bin/env python3
"""End-to-end smoke test for DocuFlow AI.

Drives the real HTTP API through the whole production pipeline and prints what
each stage actually produced. Run the backend first:

    python scripts/smoke_test.py --minutes 1 --language en
    python scripts/smoke_test.py --minutes 5 --language hi --wait 900
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8000"
client = httpx.Client(base_url=BASE, timeout=900.0)
failures: list[str] = []


def step(name: str) -> None:
    print(f"\n=== {name} ===", flush=True)


def ok(label: str, detail: object = "") -> None:
    print(f"  [ok]   {label} {detail}", flush=True)


def bad(label: str, detail: object = "") -> None:
    print(f"  [FAIL] {label} {detail}", flush=True)
    failures.append(f"{label} {detail}")


def check(response: httpx.Response, label: str) -> dict | list | None:
    if response.status_code >= 400:
        bad(label, f"HTTP {response.status_code}: {response.text[:400]}")
        return None
    try:
        return response.json()
    except json.JSONDecodeError:
        return {"raw": response.text[:200]}


def wait_for_render(job_id: int, timeout: int) -> dict | None:
    started = time.time()
    last = -1
    while time.time() - started < timeout:
        response = client.get(f"/api/render/{job_id}/status")
        job = check(response, "render status")
        if not job:
            return None
        progress = int(job.get("progress") or 0)
        if progress != last:
            print(f"  … {progress:3d}%  {job.get('stage')}: {job.get('message')}", flush=True)
            last = progress
        if job.get("status") in ("completed", "failed"):
            return job
        time.sleep(2)
    bad("render timeout", f"job {job_id} did not finish in {timeout}s")
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=int, default=1)
    parser.add_argument("--language", default="en", choices=["en", "hi"])
    parser.add_argument("--wait", type=int, default=900)
    parser.add_argument("--no-render", action="store_true")
    args = parser.parse_args()

    step("health")
    health = check(client.get("/api/health"), "health")
    if not health:
        return 1
    ok("backend", health)

    step("create project")
    project = check(client.post("/api/projects", json={
        "title": "The Lost City of Mohenjo Daro",
        "topic": "Mohenjo Daro and the Indus Valley Civilisation",
        "language": args.language,
        "duration_minutes": args.minutes,
        "category": "Ancient History",
        "target_audience": "curious adults",
        "tone": "Deep documentary",
        "narration_style": "Deep documentary",
        "script_complexity": "standard",
        "visual_style": "cinematic",
        "aspect_ratio": "16:9",
        "resolution": "720p",
    }), "create project")
    if not project:
        return 1
    pid = project["id"]
    ok("project", f"#{pid} {project['title']}")

    step("research")
    research = check(client.post(f"/api/research/generate?project_id={pid}", json={"refresh": True}),
                     "research")
    if research:
        ok("sources", research.get("source_count"))
        ok("notes", len(research.get("notes") or []))
        for src in (research.get("sources") or [])[:3]:
            print(f"       - {src['title']}: {src['url']}")

    step("script")
    script = check(client.post(f"/api/scripts/generate?project_id={pid}",
                               json={"regenerate": True, "use_llm": False}), "script")
    if script:
        text = (script.get("script") or {}).get("content", "")
        ok("provider", script.get("provider"))
        ok("words", (script.get("script") or {}).get("word_count"))
        print("       first 300 chars: " + text[:300].replace("\n", " "))

    step("scenes")
    scenes = check(client.post(f"/api/scenes/generate?project_id={pid}"), "scenes")
    if scenes:
        ok("scene count", scenes.get("count"))
        for scene in (scenes.get("scenes") or [])[:2]:
            print(f"       #{scene['scene_no']} {scene['title']} "
                  f"({scene['duration_sec']:.1f}s) {scene['narration'][:110]}…")

    step("voice")
    voice = check(client.post(f"/api/voice/generate?project_id={pid}", json={"force": False}),
                  "voice")
    if voice:
        ok("generated", voice.get("generated"))
        ok("errors", voice.get("errors"))
        ok("narration seconds", voice.get("total_narration_seconds"))

    step("visuals")
    visuals = check(client.post("/api/media/visuals?project_id=" + str(pid),
                                json={"strategy": "auto", "force": False}), "visuals")
    if visuals:
        ok("stock", visuals.get("stock"))
        ok("generated", visuals.get("generated"))
        if visuals.get("failures"):
            print("       note:", visuals["failures"][:2])

    step("subtitles")
    subs = check(client.post(f"/api/subtitles/generate?project_id={pid}",
                             json={"font_size": 44, "highlight_words": False}), "subtitles")
    if subs:
        ok("cues", subs.get("cues"))
        print("       srt preview: " + (subs.get("srt") or "")[:180].replace("\n", " | "))

    step("seo")
    seo = check(client.post(f"/api/seo/generate?project_id={pid}", json={"use_llm": False}), "seo")
    if seo:
        ok("title", seo.get("title"))
        ok("tags", len(seo.get("tags") or []))
        ok("chapters", len(seo.get("chapters") or []))

    step("thumbnail")
    thumb = check(client.post(f"/api/thumbnail/generate?project_id={pid}",
                              json={"font_size": 86, "position": "bottom"}), "thumbnail")
    if thumb:
        ok("thumbnail", thumb.get("url"))

    if args.no_render:
        print("\nSkipping render (--no-render).")
        return 0 if not failures else 1

    step("render")
    render = check(client.post(f"/api/video/render?project_id={pid}", json={
        "resolution": "720p", "aspect_ratio": "16:9",
        "burn_subtitles": True, "add_music": True, "add_intro_outro": True,
    }), "render start")
    if not render or not render.get("job_id"):
        return 1
    job_id = render["job_id"]
    ok("job", job_id)

    job = wait_for_render(job_id, args.wait)
    if not job:
        return 1
    if job.get("status") != "completed":
        bad("render", job.get("error") or job.get("message"))
        log = check(client.get(f"/api/render/{job_id}/log"), "render log")
        if log:
            print("\n".join((log.get("log") or "").splitlines()[-15:]))
        return 1

    ok("output", job.get("output_path"))
    ok("duration", job.get("total_duration"))

    step("verify MP4 on disk")
    path = Path(job.get("output_path") or "")
    if path.exists():
        ok("file", f"{path} ({path.stat().st_size / 1048576:.2f} MB)")
        probe = httpx.get(f"{BASE}/api/media/download?path=" +
                          str(path).split("/storage/")[-1], timeout=30)
        ok("http download", probe.status_code)
    else:
        bad("output file missing", path)

    exports = check(client.get(f"/api/exports/{pid}"), "exports")
    if exports:
        ok("exports rows", len(exports))

    print("\n" + ("PIPELINE OK" if not failures else f"FAILURES:\n" + "\n".join(failures)))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
