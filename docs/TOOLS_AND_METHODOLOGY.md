# DocuFlow AI — Tools and Methodology

**Date:** 2026-12-13
**Version:** v0.9.0 (prerelease)
**Scope:** every tool this project uses, and the method used to build, test and release it.

This document answers two questions:

1. **Which tools does the project use, and for what?** (see sections 1 to 3)
2. **How was it built and how was it checked?** (sections 4 to 8)

Nothing here is aspirational. A tool is listed only if this repository imports it, invokes it,
configures it in CI, or calls its API. Where a tool was never executed in the development
environment, the table says so.

---

## Table of contents

- [1. Tool map at a glance](#1-tool-map-at-a-glance)
- [2. Backend and media tools](#2-backend-and-media-tools)
- [3. Frontend, test and operations tools](#3-frontend-test-and-operations-tools)
- [4. Method: the four phases](#4-method-the-four-phases)
- [5. Method: the production pipeline](#5-method-the-production-pipeline)
- [6. Method: verification](#6-method-verification)
- [7. Method: release](#7-method-release)
- [8. Reproduce every check](#8-reproduce-every-check)
- [9. What this method does not cover](#9-what-this-method-does-not-cover)

---

## 1. Tool map at a glance

| Layer | Tool | Version pin | What it does here |
|---|---|---|---|
| Runtime | Python | 3.11 / 3.12 | Runs the whole production engine; CI tests both |
| Runtime | Node.js | 20 | Builds the studio UI |
| Web framework | FastAPI | >= 0.110 | 98 operations on 86 paths, OpenAPI at `/docs` |
| ASGI server | Uvicorn | >= 0.27 | Dev server; single-port production mode |
| Data models | Pydantic | >= 2.6 | Request/response schemas and settings |
| Database | SQLite | bundled, WAL | 21 tables, idempotent migrations, job records |
| Media engine | FFmpeg + FFprobe | 7.0 tested, 5.x+ works | Every frame, mix, subtitle burn and file check |
| Images | Pillow | >= 10.2 | Title art and 1280x720 thumbnails |
| HTTP client | httpx | >= 0.27 | Wikipedia, Wikimedia Commons, Openverse |
| Config | python-dotenv | >= 1.0 | Optional `.env` loading |
| Online speech | Edge TTS | >= 6.1 | Neural narration, English and Hindi |
| Offline speech | Piper / eSpeak NG | optional | Narration with no network |
| 3D | Blender | 3.6+ optional | Procedural scenes turned into video clips |
| Crypto | cryptography (Fernet) | >= 42 | YouTube OAuth tokens encrypted at rest |
| UI framework | React | 18.3 | 14 studio screens |
| Language (UI) | TypeScript | 5.5 | Strict typed API client and store |
| Bundler | Vite | 5.4 | Dev proxy (`/api`, `/files`) and production build |
| Styling | Tailwind CSS + PostCSS + Autoprefixer | 3.4 | The dark studio design system |
| Routing | React Router | 6.26 | Screens inside a persistent sidebar shell |
| Charts | Recharts | 2.12 | Dashboard activity charts |
| Icons | Lucide React | 0.451 | Icon set |
| Tests | pytest | >= 8 | 100 backend tests over the real pipeline |
| Type gate | TypeScript compiler | 5.5 | `tsc --noEmit`, required in CI |
| CI | GitHub Actions | — | Backend on Ubuntu **and** Windows (3.11, 3.12) + frontend build |
| Packaging | Docker (multi-stage), Render Blueprint | — | One-image deploy; free-tier `render.yaml` |
| Tunnel | cloudflared | helper script | Temporary public HTTPS URL |
| External data | Wikipedia REST, Wikimedia Commons, Openverse | keyless | Real, linkable sources and licensed images |
| Optional LLM | Ollama or any OpenAI-compatible endpoint | optional | Richer prose than the built-in writer |
| Optional publish | YouTube Data API v3 + OAuth 2.0 | optional | Upload behind an approval gate |

---

## 2. Backend and media tools

### 2.1 FFmpeg — the core of the product

FFmpeg does the actual film work. The code calls it as a subprocess and reads its output;
there is no other video library.

| FFmpeg feature | Used for | Where |
|---|---|---|
| `zoompan` | Ken Burns move on each still | `app/video_engine/renderer.py` |
| `scale` / `setsar` | 2x upscale before the move, square pixels | same |
| concat demuxer | Final join of scene bodies and dissolves | same |
| `adelay`, `amix (normalize=0)` | Narration placed at absolute timeline positions | same |
| `atempo` | Speed fit inside 0.85-1.20 | `app/services/audio_sync.py` |
| `alimiter`, `loudnorm` | Peak safety and -16 LUFS target | renderer |
| `subtitles` (ASS) | Burned-in captions, Devanagari included | renderer + `app/services/subtitles.py` |
| `lavfi` | Six royalty-free music beds, synthesised locally | `app/services/music.py` |
| `-progress` | Render percent parsed from stdout into `render_jobs` | renderer |
| FFprobe | Post-render validation: codec, size, duration, loudness | `app/video_engine/validate.py` |

### 2.2 Optional media tools

| Tool | State in this repository | What is verified |
|---|---|---|
| **Blender** | `app/services/blender_engine.py` writes a bpy script, runs `blender -b -P`, stores the clip | Script compiles; no Blender binary existed here, so no 3D file was produced |
| **Piper** | Provider in `app/voice_engine/`, model discovery, language inference | Discovery and Edge fallback tested; no `.onnx` model here |
| **eSpeak NG** | Last-resort local voice | Detected when present |
| **Edge TTS** | Default voice, `en-US-GuyNeural`, `hi-IN-MadhurNeural` | Real MP3/WAV produced for both languages |

### 2.3 Data sources

| Source | Auth | Used for |
|---|---|---|
| Wikipedia REST API | none | Article text, summary, links kept per fact |
| Wikimedia Commons API | none | Photographs with the licence recorded next to the file |
| Openverse API | none | Alternative CC-licensed image search |

No key, no account and no paid plan is needed for the core pipeline. That is a design rule,
not a happy accident.

---

## 3. Frontend, test and operations tools

| Tool | Role | Check it enables |
|---|---|---|
| Vite dev server | Serves the UI and proxies `/api` + `/files` to port 8000 | One origin in the browser, no CORS |
| `tsc --noEmit` | Type gate over the whole UI | CI fails on any type error |
| `npm run build` | Production bundle | Confirms the app compiles for release |
| `scripts/smoke_test.py` | Drives a full run against a live backend | Research to render to MP4 on disk |
| pytest | Unit and pipeline tests | 100 passed, 1 skipped |
| GitHub Actions `ci.yml` | Backend Ubuntu + Windows matrix, frontend build | 5 of 5 jobs green on `bfa90c6` |
| Dockerfile (multi-stage) | Node build stage + Python runtime stage | Present; never built here (no daemon) |
| `render.yaml` | Render Blueprint with `/api/health` check | Present; not applied by this project |
| `scripts/install_ffmpeg_linux.sh` | Static FFmpeg into `~/bin`, no root | Used to get FFmpeg 7.0.2 here |
| `scripts/dev.sh`, `scripts/dev.ps1` | Start backend and UI together | Documented start path for both OSes |
| `Makefile` | `install`, `test`, `docs`, `seed` | Wraps the common tasks |
| `cloudflared` helper | Temporary public URL | Documented, not run in CI |
| Git + `git archive` | Source packaging for the release | 3,770,776 B ZIP, 220 entries, SHA-256 recorded |
| `sha256sum` | Integrity check of the release asset | Hash matched after a fresh download |
| Headless browser (Playwright) | Console and screenshot check of the running studio | Zero console errors on the preview origin |

---

## 4. Method: the four phases

The build followed one rule throughout: **measure first, claim later**.

### Phase A — Audit before writing code

- Every backend module was opened and traced, not sampled.
- Each feature got one of four labels: **Working**, **Partial**, **Not implemented**, **Blocked**.
- Findings went into `docs/PROJECT_AUDIT.md` and `docs/FEATURE_STATUS.md` with the file and line
  that decided the label.
- A test that had never executed (`test_e2e_blender.py`) was found this way. It had been counted
  as a pass for a module that was never wired in.

### Phase B — Fix the cause, then add the test that would have caught it

- Bugs were logged in `docs/BUG_REPORT.md` as cause, fix, status. Example: BUG-015, a
  `KeyError('content')` that broke the automation `scenes` stage, was found by running a full
  production, not by reading code.
- A missing route was **implemented**, never mocked into the test. When `GET /api/media/library`
  returned 404 while a test asserted 200, the endpoint was written for real.
- Where a feature could not run (Blender, Piper, YouTube), the code was wired to report the
  missing piece to the UI instead of failing silently or pretending.

### Phase C — Interface work against real data

- The 14 screens were built on the real API; there are no dead controls.
- Durations, counts and progress come from database rows and measured audio, not timers.
- The ten screenshots in `assets/screenshots/` are captures of this build at 1440x900.

### Phase D — Say what is true

- Each capability carries its evidence: a test name, an endpoint response, or an FFprobe reading.
- Anything not executed in this environment is written as *not executed here*, never as working.
- The release notes repeat that split, so a reader of the release page sees the same facts as a
  reader of the README.

---

## 5. Method: the production pipeline

The pipeline is a chain of small, restartable stages. Each stage writes its result to SQLite and
to disk, so a failed run resumes instead of starting again.

| Step | Method | Rule that keeps it honest |
|---|---|---|
| Research | Wikipedia REST with stored URLs, retrieval date, reliability note | A fact without its link is not stored |
| Script | Template writer with a word budget from a measured words-per-minute rate | Never invents dates, names or numbers |
| Scenes | 6 to 12 scenes, editable timeline | Scene length comes from measured audio |
| Voice | Edge TTS, Piper or eSpeak | Real audio file or a clear error |
| Visuals | Wikimedia Commons first, generated title art as fallback, uploads allowed | Licence stored with every downloaded image |
| Subtitles | SRT, VTT, ASS timed from the audio | Devanagari checked frame by frame |
| Music | `lavfi` synthesis per mood | Royalty-free by construction, not by licence text |
| Render | Per-scene clip, dissolve clips, concat, narration mix, master | Generated media is always the source of truth |
| Validation | FFprobe reads the finished file | Duration must match the plan, audio must not be silent |
| Publish | Thumbnail, SEO, optional upload | Upload requires an explicit approval checkbox |

Design rules that came out of real failures:

1. **Do not trust `xfade`.** This FFmpeg build rejects the intermediate stream, so each boundary
   is rendered as its own short dissolve clip and everything is concatenated once.
2. **Speech is never crossfaded.** Narration is placed at absolute positions with `adelay` and
   summed, so no word is clipped at a join.
3. **Validate the artefact, not the intent.** The render is a pass only when FFprobe agrees with
   the plan within 0.1 s.

---

## 6. Method: verification

Every check lands in one of three columns. The third column never counts as a pass.

| Column | Meaning | Example |
|---|---|---|
| **Checked and passing** | Ran here, result recorded | 100 pytest tests; a 70.3 s MP4 matching a 70.4 s plan |
| **Checked and failing** | Ran here, defect found | `KeyError('content')` in the automation stage |
| **Not checkable here** | Tool, binary, account or OS missing | Blender render, Piper voice, YouTube upload, `docker build` |

Checks used, smallest first:

```bash
PYTHONPATH=backend .venv/bin/python -m pytest tests -q     # 100 passed, 1 skipped
(cd frontend && npx tsc --noEmit && npm run build)          # type gate + bundle
python scripts/smoke_test.py --minutes 1 --wait 600         # full production vs live API
ffprobe -v error -show_format -show_streams <file.mp4>      # independent file check
```

After those, two end-to-end confirmations:

- A full automatic run: 11 stages, one film, exported and downloaded over HTTP with the byte
  count matched.
- A real browser load of the same origin: dashboard with live data, all API calls 200, thumbnails
  200, zero console errors.

CI repeats the cheap checks on every push: backend suite on Ubuntu and Windows for Python 3.11 and
3.12 with real FFmpeg installed, plus the frontend typecheck and build. The badge in the README
points at the live result.

---

## 7. Method: release

The release rule was: **a version number is earned, not chosen.**

| Gate | Requirement | Result for v0.9.0 |
|---|---|---|
| Source complete and reproducible | Every tracked file in the asset, clone works | 183 files; fresh clone verified |
| Automated checks green | CI all jobs pass | 5 of 5 on `bfa90c6` |
| Core pipeline executed | A real film rendered and validated | Yes, several, 0.1 s from plan |
| Every advertised feature executed | Blender, Piper, YouTube run for real | **No** so it is a pre-release, not v1.0.0 |
| Honest notes | Notes state what did not run | Yes |
| Asset integrity | SHA-256 recorded and re-checked | Matched after download |

Steps taken, in order:

1. Build the asset with `git archive`, so only tracked files ship: no `.env`, no
   `node_modules`, no `storage/`.
2. Record size, entry count and SHA-256 of the ZIP.
3. Publish the release as a **prerelease**, because three advertised features have never executed.
4. Download the asset again and compare the hash with the reported one.
5. Clone the repository into a clean directory and confirm the key files exist.
6. Check the CI run and the badge URL.

The version stays at **0.9.0** until Blender, Piper and the YouTube upload each produce a real
artefact on a real machine. The gap is written in `CHANGELOG.md`,
[`FEATURE_STATUS.md`](FEATURE_STATUS.md) and the README, not hidden.

---

## 8. Reproduce every check

```bash
# 1. dependencies
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt
(cd frontend && npm ci)
bash scripts/install_ffmpeg_linux.sh          # or: winget install --id Gyan.FFmpeg -e

# 2. tests and type gate
PYTHONPATH=backend .venv/bin/python -m pytest tests -q
(cd frontend && npx tsc --noEmit && npm run build)

# 3. run the studio
bash scripts/dev.sh                            # backend :8000, UI :3000

# 4. full production against the live API
python scripts/smoke_test.py --minutes 1 --wait 600

# 5. independent check of the produced film
ffprobe -v error -show_entries format=duration:stream=codec_name,width,height \
        -of default=noprint_wrappers=1 storage/projects/project_*/video/*.mp4
```

Expected on a machine with FFmpeg and no Blender: tests `100 passed, 1 skipped`, typecheck exit 0,
build success with one chunk-size advisory.

---

## 9. What this method does not cover

- **No Blender render** — no binary in the development environment. A 3D clip must be produced on a
  machine with Blender 3.6+ before that feature can be called working.
- **No Piper voice** — no `.onnx` model installed; only discovery and fallback are tested.
- **No YouTube upload** — the code path and the approval gate exist; a real upload needs the
  user's own Google Cloud OAuth client.
- **No Windows run** — a matrix job compiles and tests the backend on Windows, but drive detection,
  `os.startfile` and the PowerShell scripts were never exercised on a real Windows desktop.
- **No `docker build`** — no Docker daemon here; the Dockerfile is unbuilt.
- **No listening test** — loudness is measured (-19.5 dB mean), not judged by ear.
- **No live public deployment** — `render.yaml` is ready; nobody applied it.

Each of these is a task with an owner and a definition of done, not a claim. That is the
methodology in one line: **run it, record what happened, and write down what you could not run.**
