![DocuFlow AI — from topic to documentary, automatically](assets/branding/banner.svg)

# DocuFlow AI

**Turn a topic into a finished documentary — research, script, narration, visuals, subtitles, music and a real MP4 — on one machine, with no paid API in the core pipeline.**

DocuFlow AI is a self-hosted documentary production studio for YouTube. You give it a subject; it runs
the production line: **research → fact gathering → script → scene plan → narration → visuals → subtitles
→ music → FFmpeg render → thumbnail → SEO → optional upload**. The UI is a real 14-module studio with no
dead controls, and the backend does real work — it writes script files, synthesises audio, downloads
licensed imagery and encodes a validated H.264/AAC film.

[![CI](https://github.com/dikshantbadole0408/docuflow-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/dikshantbadole0408/docuflow-ai/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.5-3178C6?logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-5-646CFF?logo=vite&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind-3.4-06B6D4?logo=tailwindcss&logoColor=white)
![FFmpeg](https://img.shields.io/badge/FFmpeg-7.0-007808?logo=ffmpeg&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?logo=sqlite&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-multi--stage-2496ED?logo=docker&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-3DA639)

---

## Table of contents

- [What it does](#what-it-does)
- [Screenshots](#screenshots)
- [Tech stack & tools](#tech-stack--tools)
- [What actually works](#what-actually-works-verified)
- [Quick start](#quick-start)
- [The production pipeline](#the-production-pipeline)
- [Project layout](#project-layout)
- [The render pipeline, explained](#the-render-pipeline-explained)
- [Configuration](#configuration)
- [Tests & CI](#tests--ci)
- [Deployment](#deployment)
- [Known limitations](#known-limitations)
- [Documentation map](#documentation-map)
- [Contributing](#contributing)
- [License](#license)

---

## What it does

| Stage | What the app produces |
|---|---|
| **Research** | Sources from Wikipedia/Wikimedia with URL, retrieval date and a reliability note — every fact keeps the link it came from |
| **Script** | English or Hindi narration, budgeted from a measured words-per-minute rate, split into 6–12 scenes |
| **Scenes** | An editable timeline; scene durations come from the *measured* audio, not the plan |
| **Voice** | Real MP3/WAV narration (Edge TTS online, Piper or eSpeak offline) |
| **Visuals** | Licensed Wikimedia/Openverse photos with credit stored, generated title art, or your own uploads |
| **Subtitles** | SRT, VTT and burned-in ASS timed to the narration, Devanagari included |
| **Music** | Six moods synthesised locally with FFmpeg `lavfi` — royalty-free by construction |
| **Render** | A validated 480p/720p/1080p H.264 + AAC MP4 with Ken Burns motion, crossfades, `loudnorm` |
| **Publish** | 1280×720 thumbnail, SEO title/description/tags/chapters, optional YouTube upload with an approval gate |

Everything is local-first: the database is SQLite, media lives on your disk, and no third-party service
is required to get from a topic to a playable film.

---

## Screenshots

Real captures of this build running against its SQLite database at 1440×900 — not mockups. What each
screen demonstrates is documented in [`assets/screenshots/README.md`](assets/screenshots/README.md).

| Screen | Capture |
|---|---|
| **Studio dashboard** — projects, finished runtime, storage, production activity | ![Studio dashboard](assets/screenshots/01-dashboard.webp) |
| **New Documentary** — the real creation brief (topic, language, length, tone) | ![New Documentary](assets/screenshots/02-new-documentary.webp) |
| **Research Studio** — live sources, quoted facts and planning prompts kept apart | ![Research Studio](assets/screenshots/03-research-studio.webp) |
| **Script Editor** — a 12-scene script with scene count, word count and length budget | ![Script Editor](assets/screenshots/04-script-editor.webp) |
| **Scene Planner** — the timed, editable timeline that drives the render | ![Scene Planner](assets/screenshots/05-scene-planner.webp) |
| **Blender Animation** — 3D controls, and the honest "Blender not installed" banner | ![Blender Animation](assets/screenshots/06-blender-animation.webp) |
| **Voiceover Studio** — narration provider, per-scene audio and pacing controls | ![Voiceover Studio](assets/screenshots/07-voice-studio.webp) |
| **Subtitle Studio** — cues timed from measured audio, SRT/VTT export, burn-in style | ![Subtitle Studio](assets/screenshots/08-subtitles.webp) |
| **Automatic Production** — the one-button pipeline and its live stage list | ![Automatic Production](assets/screenshots/09-automatic-production.webp) |
| **Export & Publishing** — SEO prefilled, upload guards, "API not configured" state | ![Export & Publishing](assets/screenshots/10-export-publishing.webp) |

---

## Tech stack & tools

Everything below is actually imported, invoked or configured by this repository — no aspirational logos.
The same list with versions, roles and the checks behind each one is in
[`docs/TOOLS_AND_METHODOLOGY.md`](docs/TOOLS_AND_METHODOLOGY.md).

| Layer | Tool | Version | Used for |
|---|---|---|---|
| **Language (backend)** | Python | 3.11 / 3.12 (CI tests both) | The whole production engine |
| **API framework** | FastAPI | ≥ 0.110 | 98 operations across 86 paths, OpenAPI at `/docs` |
| **ASGI server** | Uvicorn (`[standard]`) | ≥ 0.27 | Dev server and the single-port production mode |
| **Validation / models** | Pydantic | v2 (≥ 2.6) | Request/response schemas and settings validation |
| **Database** | SQLite (WAL) | bundled | 21 tables, idempotent migrations, background job records |
| **Video engine** | FFmpeg + FFprobe | 7.0 (tested), 5.x+ works | Every frame, dissolve, mix, subtitle burn and file validation |
| **Online TTS** | Edge TTS | ≥ 6.1 | `en-US-GuyNeural`, `hi-IN-MadhurNeural` and other neural voices |
| **Offline TTS** | Piper / eSpeak NG | optional | Offline narration when a `.onnx` model or eSpeak binary is present |
| **3D scenes** | Blender | 3.6+ (optional) | Procedural set, character, camera move, EEVEE render, Cycles CPU fallback |
| **Images / thumbnails** | Pillow | ≥ 10.2 | Title art, 1280×720 thumbnails, subtitle-safe composition |
| **HTTP client** | httpx | ≥ 0.27 | Wikipedia REST, Wikimedia Commons, Openverse |
| **Config** | python-dotenv | ≥ 1.0 | `.env` loading, always optional |
| **Crypto** | cryptography (Fernet) | ≥ 42 | YouTube OAuth tokens encrypted at rest |
| **Research** | Wikipedia REST + Wikimedia Commons API | keyless | Real, linkable sources and licensed imagery |
| **Search (optional)** | Openverse API | keyless | Alternative CC-licensed image search |
| **LLM (optional)** | Ollama / any OpenAI-compatible endpoint | optional | Upgrade the built-in deterministic writer to richer prose |
| **Publishing (optional)** | YouTube Data API v3 + OAuth 2.0 | optional | Resumable upload behind an explicit approval gate |
| **Language (frontend)** | TypeScript | 5.5 | Strict typed API client and app store |
| **UI framework** | React | 18.3 | 14 studio screens |
| **Build tool** | Vite | 5.4 | Dev server with `/api` + `/files` proxy, production build |
| **Styling** | Tailwind CSS + PostCSS + Autoprefixer | 3.4 | The studio design system, dark theme |
| **Routing** | React Router | 6.26 | Screen routing with a persistent sidebar shell |
| **Charts** | Recharts | 2.12 | Dashboard activity charts |
| **Icons** | Lucide React | 0.451 | The icon set used throughout |
| **Testing** | pytest | ≥ 8 | 100 backend tests covering the real pipeline |
| **CI** | GitHub Actions | — | Backend on Ubuntu **and** Windows (3.11 + 3.12), frontend typecheck + build |
| **Packaging** | Docker (multi-stage), Render Blueprint | — | One-image deployment; `render.yaml` for the free tier |
| **Tunnelling** | cloudflared (helper script) | — | Share the studio on a temporary HTTPS URL |
| **Lint / format** | TypeScript compiler + pytest | — | `tsc --noEmit` is a required CI gate |
| **License** | MIT (code), SIL OFL 1.1 (bundled Noto fonts) | — | Redistribution terms |

---

## What actually works (verified)

| Capability | Status | How it was verified |
|---|---|---|
| Dashboard, project CRUD, history, duplication | Working | Driven through the running API |
| Research from real sources | Working | Wikipedia REST/API; live sources and notes stored per project |
| Script generation (EN + HI), duration-budgeted | Working | Template writer, 6–12 scenes, word budget from 142/128 wpm |
| Scene planner with editable timeline | Working | Durations recalculated from measured audio |
| Male narration (English + Hindi) | Working | Edge TTS `en-US-GuyNeural`, `hi-IN-MadhurNeural` — real audio produced |
| Visuals | Working | Wikimedia Commons (licence stored) + local generated title art |
| Subtitles | Working | SRT/VTT exported, ASS burned in; Devanagari checked frame-by-frame |
| Background music | Working | Synthesised locally with FFmpeg `lavfi` |
| MP4 render | Working | English and Hindi films rendered, 1280×720, H.264 + AAC, FFprobe-validated |
| Thumbnail (1280×720) | Working | Rendered with Pillow, JPG + PNG |
| SEO metadata | Working | Title, description with chapters, tags, hashtags, pinned comment |
| Blender 3D scenes | Implemented, **not** executed here | No Blender binary in this environment; the UI says so instead of pretending |
| Piper narration | Implemented, **not** executed here | No `.onnx` voice model installed |
| YouTube OAuth + upload | Implemented, **not** live-tested | Needs your own Google Cloud OAuth client; degrades with a clear message |

The full, per-feature breakdown — including what was deliberately left out — is in
[`docs/FEATURE_STATUS.md`](docs/FEATURE_STATUS.md) and [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md).

---

## Quick start

**Requirements:** Python 3.11+, Node.js 20+, npm, and FFmpeg + FFprobe on `PATH` (tested with 7.0.2).
Allow ~15 GB of disk for `storage/` if you render long films.

### Linux / macOS

```bash
git clone https://github.com/dikshantbadole0408/docuflow-ai.git
cd docuflow-ai

python3 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt   # app deps + pytest
(cd frontend && npm ci)

cp .env.example .env                                    # optional
bash scripts/install_ffmpeg_linux.sh                    # static FFmpeg into ~/bin, no root
bash scripts/dev.sh                                     # backend :8000 + studio UI :3000
```

### Windows (PowerShell)

```powershell
git clone https://github.com/dikshantbadole0408/docuflow-ai.git
cd docuflow-ai

winget install --id Gyan.FFmpeg -e                      # or https://www.gyan.dev/ffmpeg/builds/
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
Copy-Item .env.example .env

cd frontend ; npm install ; cd ..
.\scripts\dev.ps1                                       # both processes, one command
```

Open **<http://localhost:3000>** — the Vite dev server proxies `/api` and `/files` to port 8000, so the
browser only ever talks to one origin. Interactive API docs live at **<http://127.0.0.1:8000/docs>**.

### Docker (single origin, production-style)

```bash
docker build -t docuflow-ai .
docker run --rm -p 8000:8000 -v "$PWD/storage:/app/storage" docuflow-ai
# open http://127.0.0.1:8000
```

`make install` / `make test` / `make docs` / `make seed` wrap the common tasks and pick up `.venv`
automatically. Building the frontend and then starting `uvicorn` serves the whole app from port 8000
with no separate static server.

---

## The production pipeline

1. **Create a project** — topic, language, duration, category, tone, style, resolution.
2. **Research runs** — sources and dated facts are stored *with their URLs*.
3. **Review research** — locally generated text is labelled *planning guidance*, never presented as fact.
4. **Generate the script** — edit freely; your edits are marked `user-edited` and never auto-replaced.
5. **Plan scenes** — reorder, retime, rewrite, add or delete scenes.
6. **Narrate** — real audio duration becomes the scene duration.
7. **Assign visuals** — Wikimedia first, generated fallback, or your own upload.
8. **Generate subtitles** — timed from measured narration, not estimates.
9. **Music** — a mood-matched bed synthesised locally, mixed low under the voice.
10. **Render** — Ken Burns motion, crossfades, narration sync, `loudnorm`, optional burned subtitles.
11. **Watch / download** — the MP4 plays in the editor or any player.
12. **Thumbnail + SEO** — 1280×720 art, title, description with chapters, tags, hashtags.
13. **Publish (optional)** — connect a YouTube channel and approve each upload explicitly.
14. **Resume anything** — every project keeps its stage state; the dashboard shows what completed.

---

## Project layout

```
backend/
  main.py                     FastAPI app, static media mounts, SPA serving
  app/
    api/                      one router per module (projects, research, scripts, scenes,
                              voice, media, subtitles, render, thumbnail, seo, youtube,
                              settings, dashboard)
    core/                     config, SQLite schema, utils, security, logging, file URLs
    ai_engine/                llm.py (pluggable), script_engine.py, text_bank.py
    research_engine/          Wikipedia + Wikimedia research, source storage
    voice_engine/             Edge TTS / Piper / eSpeak / silent fallbacks
    video_engine/             ffmpeg_utils.py, renderer.py, validate.py
    services/                 scenes, subtitles, music, visuals, thumbnails, SEO, jobs,
                              storage, blender_engine.py
    youtube/                  OAuth 2.0 + resumable upload
frontend/
  src/pages/                  14 studio screens
  src/components/             layout, sidebar, UI kit
  src/lib/                    typed API client, app store, formatters
storage/                      projects/ media/ voiceovers/ exports/ thumbnails/ music/ temp/ logs/
docs/                         audit, architecture, API reference, database design, runbooks
scripts/                      dev, FFmpeg installer, tunnel, smoke test, docs generator, seed
tests/                        100 backend tests (unit + pipeline)
```

---

## The render pipeline, explained

1. **Each scene becomes its own clip** — image → 2× upscale → `zoompan` (Ken Burns) → exactly the
   narration duration + 0.75 s tail, with the padded narration muxed in. A scene with a Blender clip
   uses that 3D clip instead.
2. **Clips are not joined with `xfade`** — this FFmpeg build rejects the intermediate stream
   (`The inputs needs to be a constant frame rate; current rate of 1/0 is invalid`). Each boundary is
   rendered as its own short dissolve clip, bodies are trimmed to their planned length, and everything
   is concatenated once with the concat demuxer (hard concat as fallback).
3. **Narration is placed at absolute timeline positions** with `adelay` and summed with
   `amix (normalize=0)`. Speech is never crossfaded, so no word is clipped at a join.
4. **The final mux** adds the looped music bed at low volume, `alimiter` + `loudnorm` (I = −16 LUFS),
   optional burned ASS subtitles and watermark, then **validates the file with FFprobe** and stores the
   result with the job.

Progress is parsed from FFmpeg's `-progress` output into `render_jobs` and polled by the UI; rendering
runs in a worker thread, so the API stays responsive.

---

## Configuration

Copy `.env.example` to `.env` — everything in it is optional, and the app starts without it. The keys
you are most likely to touch:

| Variable | Purpose |
|---|---|
| `DOCUFLOW_STORAGE_DIR` | Where the database, media, renders and temp segments live |
| `DOCUFLOW_DB_PATH` | Override the SQLite file location |
| `FFMPEG_PATH` / `FFPROBE_PATH` | Point at binaries that are not on `PATH` |
| `DOCUFLOW_TTS_PROVIDER` | `edge` (default), `piper` or `espeak` |
| `DOCUFLOW_LLM_PROVIDER`, `DOCUFLOW_LLM_BASE_URL`, `DOCUFLOW_LLM_MODEL` | Use Ollama or any OpenAI-compatible endpoint for script/SEO prose |
| `BLENDER_PATH` / `PIPER_PATH` | Enable optional 3D scenes / offline narration |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Your own OAuth client for YouTube upload |
| `DOCUFLOW_MAX_UPLOAD_MB` | Cap for manual media uploads |

**No API keys are stored in the database.** Secrets belong in `.env`, which is git-ignored; YouTube
tokens are encrypted at rest with a local Fernet key (`.secret_key`, `chmod 600`).

---

## Tests & CI

```bash
# backend — 100 passed, 1 skipped (the skip needs a Blender binary)
PYTHONPATH=backend .venv/bin/python -m pytest tests -q

# frontend
cd frontend && npx tsc --noEmit && npm run build
```

`scripts/smoke_test.py` drives a full production run against a live backend (research → script →
scenes → voice → visuals → subtitles → SEO → thumbnail → render) and verifies the MP4 and download
endpoint. `.github/workflows/ci.yml` runs the backend suite on **Ubuntu and Windows** for Python 3.11
and 3.12 with real FFmpeg installed, plus the frontend typecheck and production build.

---

## Deployment

Rendering needs FFmpeg, Blender and persistent disk, which rules out free serverless tiers for the
production engine. The model is **local-first with optional public exposure**; full reasoning and
verified free-tier numbers are in [`docs/DEPLOYMENT_PLAN.md`](docs/DEPLOYMENT_PLAN.md).

| Mode | What you get | Needs |
|---|---|---|
| **A. Local studio** | everything: real renders, persistent projects | your machine (authoritative install) |
| **B. Temporary public URL** | UI + API on `https://<words>.trycloudflare.com` while your PC is on | `cloudflared`, no account |
| **C. Always-on public shell** | the app on Render's free Docker tier, data resets on restart | Render account (free, no card) |
| **D. Named tunnel + Access** | stable hostname and a real sign-in gate | a Cloudflare account and a domain |

Mode C is a one-click Blueprint: **Render → New → Blueprint → select this repository → Apply**.
`render.yaml` builds the `Dockerfile`, serves UI and API on one origin and health-checks `/api/health`.
The free instance has ephemeral disk — treat it as a shareable demo, not film storage.

> The app has **no built-in login**: it is a single-operator studio. Anyone with the URL can use it, so
> close a tunnel when you are done or front it with Cloudflare Access.

---

## Known limitations

- The built-in (no-LLM) writer is deterministic and deliberately factual — honest but formulaic. It never
  invents dates, names or numbers; connect Ollama for richer prose.
- Procedural fallback visuals are title art, not photographs. Use Wikimedia or uploads for archival imagery.
- 1080p works but is slow on 8 GB / integrated graphics; 720p is the default for a reason.
- Blender renders, Piper narration and the YouTube upload have never run in the development environment
  (no binary, model or OAuth client). The API reports the missing piece instead of failing silently.
- SRT/VTT timings are narration-relative; the burned-in version accounts for the intro card automatically.

---

## Documentation map

| Document | Contents |
|---|---|
| [`docs/PROJECT_AUDIT.md`](docs/PROJECT_AUDIT.md) | Phase 1 audit: every module measured, not sampled |
| [`docs/FEATURE_STATUS.md`](docs/FEATURE_STATUS.md) | every feature marked Working / Partial / Not implemented / Blocked |
| [`docs/BUG_REPORT.md`](docs/BUG_REPORT.md) | bugs found, each with cause and fix status |
| [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) | the milestone plan M1–M8 |
| [`docs/DEPLOYMENT_PLAN.md`](docs/DEPLOYMENT_PLAN.md) | free hosting options, verified limits, security model |
| [`docs/WINDOWS_SETUP.md`](docs/WINDOWS_SETUP.md) | step-by-step Windows install incl. Blender, Piper, tunnel |
| [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) | how to use every studio page |
| [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md) | what was tested, what was not, and why |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Mermaid diagrams: context, modules, data model, production flow, render pipeline, job states |
| [`docs/api/API_REFERENCE.md`](docs/api/API_REFERENCE.md) | all 98 operations on 86 paths, generated from the served OpenAPI |
| [`docs/database/`](docs/database/README.md) | schema (21 tables), ER diagram, migrations, seed, backup and restore |
| [`docs/TOOLS_AND_METHODOLOGY.md`](docs/TOOLS_AND_METHODOLOGY.md) | every tool used, what it does, and the method used to build, test and release |
| [`docs/AI_WORK_LOG.md`](docs/AI_WORK_LOG.md) | chronological record of the build, including commit messages |
| [`assets/screenshots/`](assets/screenshots/README.md) | the ten screenshots and what each demonstrates |
| [`CHANGELOG.md`](CHANGELOG.md) | version history in Keep a Changelog form |

---

## Contributing

Issues and pull requests are welcome — read [`CONTRIBUTING.md`](CONTRIBUTING.md) for setup, branch and
commit conventions and the checks a change must pass, and [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md)
for the ground rules. Security problems go through [`SECURITY.md`](SECURITY.md), never a public issue.

Two expectations are deliberate: **one logical change per pull request**, and an **honest note of what
you actually ran**. Blender renders, Piper narration and YouTube uploads cannot be verified on every
machine; saying so is better than claiming otherwise.

---

## License

MIT — see [`LICENSE`](LICENSE). Use, modify and redistribute freely, including commercially, provided
the copyright and permission notices are retained.

The three Noto fonts in `storage/fonts/` are **not** MIT: they are Google Noto fonts under the SIL Open
Font License 1.1, which allows bundling and redistribution but keeps the fonts (and derivatives) under
the OFL. Wikimedia images downloaded by the research engine keep the licence recorded with each asset
and must be credited as that licence requires.

## Acknowledgements

[FastAPI](https://fastapi.tiangolo.com/) · [React](https://react.dev/) · [Vite](https://vite.dev/) ·
[Tailwind CSS](https://tailwindcss.com/) · [SQLite](https://sqlite.org/) ·
[FFmpeg](https://ffmpeg.org/) (every frame, every music bed, every validation) ·
[Blender](https://www.blender.org/) · [Piper](https://github.com/rhasspy/piper) ·
[Edge TTS](https://github.com/rany2/edge-tts) · [Wikipedia](https://www.wikipedia.org/) and
[Wikimedia Commons](https://commons.wikimedia.org/) for keyless sources and imagery ·
[Noto fonts](https://fonts.google.com/noto) under the SIL OFL 1.1.
