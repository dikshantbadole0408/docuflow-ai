# DocuFlow AI — Feature Status

**Last updated:** 2026-12-05
**Branch:** `freebuff/251d11ac8be4ffc9a50252ac`
**Legend**

| Status | Meaning |
|---|---|
| **Working** | Exercised here (tests, API probes, real renders) and the result was inspected |
| **Partially Working** | The code path is complete but at least one required external program, model or account was unavailable, so it has never produced real output |
| **Not Implemented** | No code path exists |
| **Blocked by External Service** | Code exists and behaves correctly, but needs credentials/hardware I do not have |

Rule used throughout: a module is never upgraded from *Partially Working* to *Working* because the code "looks right". It needs a real artefact (audio file, MP4, render log) or a test that asserts on the output.

---

## 1. Studio pages

| # | Module | Status | What exists | Evidence | Honest gap |
|---|---|---|---|---|---|
| 1 | Dashboard | **Working** | Project list, real status per project, pipeline stepper, recent activity feed, continue/delete with confirmation, error surfaces | `GET /api/dashboard`, `GET /api/projects`, `/activity`; `test_api.py` CRUD tests | — |
| 2 | New Documentary | **Working** | Topic, language (EN/HI), duration, category, tone, narration style, resolution, aspect ratio → creates a project row and storage folders | `POST /api/projects` (201), validation in `schemas.py` | — |
| 3 | Research Studio | **Partially Working** | Wikipedia REST + Wikimedia Commons collection, sources stored with URLs, dated notes, research report export | Live run stored 3 sources / 27 notes (`PROJECT_AUDIT.md` §5, run 4) | "Claim verification" is a deterministic labelling of what came from a stored source. There is **no** fact-check API, and none is claimed. Source *reliability* is a stored note field, not a computed score |
| 4 | Script Editor | **Working** | EN + HI scripts, outline → sections → scene narration, word budget from 142/128 wpm, manual editing marked `user-edited`, save/reload, `.md`/`.txt` export | `POST /api/scripts/generate`, `PUT /api/scripts/{id}`, `GET /export`; `test_api.py::test_script_save_and_read` | Built-in writer is formulaic (never invents facts). LLM upgrade optional |
| 5 | Scene Planner | **Working** | Script → scenes with number, duration, narration, visual description, camera movement, animation instruction; edit/add/delete/reorder/rewrite; timeline recalculated from measured audio | `POST /api/scenes/generate`, `PUT`, `POST /reorder`, `/timeline`; `test_api.py` scene suite | — |
| 6 | Blender Animation Studio | **Partially Working** | Discovery + honest status, procedural scene script generator, per-scene and per-project render jobs persisted in `animation_jobs`, clip save/clear, 2 s polling | `test_blender_engine.py` (9 tests: script compiles, no removed bpy APIs, clip lifecycle, clamping) | **No Blender binary exists in this environment**, so no 3D frame has ever been rendered. `test_blender_render_produces_a_video` skips. Must be validated on the user's Windows PC |
| 7 | Voice Studio | **Partially Working** | Edge TTS (verified real MP3/WAV), Piper provider with binary/model discovery and language inference, eSpeak fallback, per-scene speed/pacing, preview, export, waveform | Edge: real audio in jobs 10–15. Piper: `test_piper.py` (5 tests) | **Piper was never executed** (no piper binary/models here). It refuses to synthesise rather than pretending, and reports exactly which models are missing |
| 8 | Visual Library | **Working** | Wikimedia/Openverse/Pexels/Pixabay providers (keyless first), local generated title art, per-scene shots, licence + credit stored, manual upload, cross-project offline listing | `GET /api/media/visuals/{id}`, `/shots/{id}`, `GET /api/media/library` (new, offline), `test_api.py::test_media_library_lists_without_network` | Provider quality depends on the topic; procedural fallback is title art, not photography |
| 9 | Timeline Editor | **Working** (render/monitor slice) | Real render build: preflight checks, start render, live FFmpeg progress, log tail, MP4 playback `<video controls>`, validation panel (codec/resolution/loudness), download, retry | `POST /api/video/render`, `/api/render/{job}/status`, `/validate`, `/api/render/timeline/{id}`; job 15 → 91.72 s MP4 | It is **not** a frame-level NLE: there is no per-clip trimming/drag timeline. Scenes are retimed in Scene Planner |
| 10 | Subtitle Editor | **Working** | SRT + VTT + ASS from measured narration timing, Hindi Devanagari preserved, editable cues, timestamp edit, export, burn-in offset for the intro card | `test_subtitles.py` (10 tests, incl. Devanagari + monotonicity) | Word-level karaoke timing is not generated |
| 11 | Music Studio | **Working** | Six moods synthesised locally with FFmpeg `lavfi` (royalty-free by construction), mix level setting, library + per-project listing | `GET /api/media/music/library`, `POST /api/media/music` | Loops are generated beds, not licensed compositions |
| 12 | Thumbnail Studio | **Working** | 1280×720 JPEG+PNG composed with Pillow from the project topic/style, stored path + preview | `POST /api/thumbnail/generate`, `GET /api/thumbnail/{id}` | No image-generation model; it is a typographic composition |
| 13 | YouTube SEO | **Working** | Title, description with chapter timestamps, tags, hashtags, pinned comment; editable and persisted | `POST /api/seo/generate`, `PUT`, `GET` | — |
| 14 | Export & Publishing | **Partially Working** | Export listing per project, download endpoint, delete, MP4 validation, YouTube OAuth 2.0 + resumable upload with explicit approval gate | Renders/exports verified; `test_api.py::test_exports_list_is_empty_for_new_project` | **YouTube upload is Blocked by External Service**: needs a Google Cloud OAuth client. Never executed |
| 15 | Project History | **Working** | All projects, filters, duplication, status + export linkage, deletion with confirmation | `GET /api/projects`, `POST /{id}/duplicate` | — |
| 16 | Settings | **Working** | Persisted settings, environment capability report (FFmpeg, Blender, TTS providers, Piper models, storage, DB), storage usage + temp cleanup, YouTube setup status | `GET /api/settings/environment`, `GET /storage`, `POST /storage/cleanup` | — |
| 17 | Automation ("one click") | **Working** | 11 stages chained in a background thread with persistent `automation_runs`, cancellation, per-stage progress mirrored from real job records | Run 4 → project 7, job 15, validated 91.72 s MP4 | Stage percentages come from real work counters / FFmpeg progress, never from a timer |

## 2. Platform capabilities

| Capability | Status | Notes |
|---|---|---|
| FFmpeg scene rendering + assembly | **Working** | Verified: 1280×720 h264 + aac, Δ ≤ 0.0 s against the plan, mean −19.9 dB |
| Audio/video synchronisation | **Working** | `test_audio_sync.py`, `test_timeline_contract.py`; `adelay`/`amix` absolute placement |
| MP4 validation | **Working** | `video_engine/validate.py` via FFprobe; result stored with the job |
| Background jobs + resume | **Working** | Thread per render, `render_jobs` + `animation_jobs` + `automation_runs`; startup reconciliation |
| Error handling + input validation | **Working** | Pydantic schemas, `ValidationError` → 400, upload limits, path-traversal guard |
| File upload validation | **Working** | Extension + size allow-list, streamed to temp, 413 over limit |
| Safe file paths | **Working** | `safe_join`/`safe_filename`; public mounts limited to `PUBLIC_FOLDERS` |
| Logging | **Working** | `storage/logs/`, per-request timing, job logs |
| Responsive UI | **Working** | Sidebar collapses, grid → single column, table scroll (inspected at 390 px via CSS breakpoints, not device-tested) |
| Authentication / multi-user | **Not Implemented** | Single-operator local studio. The API trusts the loopback caller. Exposing it publicly relies on the tunnel/Cloudflare Access boundary — documented in `DEPLOYMENT_PLAN.md` |
| Production database (Postgres) | **Not Implemented** | SQLite only (WAL). Deliberate: the database lives on the operator's disk, which is the only place that also holds the media it indexes |
| Object storage (S3/R2) | **Not Implemented** | Media is local by design; export is a download |
| Server-Sent Events / WebSockets | **Not Implemented** | Progress is real but **polled** (1–2 s). No SSE/WS endpoint exists, and nothing claims otherwise |
| Authenticated local-worker protocol | **Not Implemented** | There is no separate hosted shell that dispatches work to a worker. The public URL *is* the local instance (see `DEPLOYMENT_PLAN.md` §3 mode B). Inventing a worker protocol without a host to test it against would be an untested claim |
| GitHub Actions CI | **Working** | `.github/workflows/ci.yml`: backend tests on 3.11 + 3.12 with FFmpeg, frontend typecheck + build. Runs on GitHub, not here |
| Docker image | **Working** (built-ready) | Multi-stage `Dockerfile`; see §4 for what was and was not executed |
| Render blueprint | **Working** (config only) | `render.yaml`, free plan, Docker, `/api/health` health check. Not deployed from here: no Render account is connected |
| Public deployment URL | **Blocked** | Needs the operator's hosting account or their PC running a tunnel. No URL is invented |

## 3. Tests as evidence

`PYTHONPATH=backend .venv/bin/python -m pytest tests -q` → **100 passed, 1 skipped** (skip = needs a Blender binary).

The suite is not a claim that everything works: it covers the pipeline contracts (timeline maths, sync, subtitles, Blender script generation, Piper refusal, API CRUD). The three things it cannot cover are listed in §1 as Partially Working.

## 4. What was executed in this environment vs. what was not

| Executed here | Not executable here |
|---|---|
| Backend test suite, frontend typecheck, production build | Blender render (no Blender) |
| Real FFmpeg renders + MP4 validation | Piper narration (no binary/model) |
| Live API probes against a running uvicorn | YouTube upload (no OAuth client) |
| Dockerfile authoring | `docker build` (no Docker daemon in this VM) |
| — | Render/Cloudflare deployment (no account credentials) |
| — | Windows `D:` storage default (Linux sandbox) |
