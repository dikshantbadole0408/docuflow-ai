# DocuFlow AI — Project Audit (Phase 1)

**Audit date:** 2026-12-04
**Repository:** current working tree on branch `freebuff/251d11ac8be4ffc9a50252ac`
**Baseline commit:** `45f8c96 Build DocuFlow AI: full documentary production platform` (all upgrade work is uncommitted)
**Auditor role:** full-stack / QA / documentary-pipeline review
**Rule applied:** nothing in this document is assumed. Every "working" claim below has a command or file reference behind it.

---

## 1. Method

Inspected the whole tree rather than sampling it:

| Area | How it was inspected |
|---|---|
| File inventory | `find backend frontend/src tests scripts docs -type f` |
| Size profile | `wc -l` on every backend module and frontend page |
| API surface | `grep -n "@router\."` across all 14 routers |
| Frontend wiring | read `src/lib/api.ts` end-to-end, then each page's calls |
| Runtime behaviour | live probes against the running backend on `127.0.0.1:8000` |
| Tests | `pytest tests -q` (full suite) |
| Frontend types/build | `tsc --noEmit`, `npm run build` |
| Data on disk | SQLite queries over `storage/docuflow.db`, `find` over rendered MP4s |

**Totals measured:** 9,875 lines of Python across 45 backend modules; 6,334 lines of TypeScript/TSX across 17 pages plus a UI kit; 88 HTTP route handlers; 20 SQLite tables.

---

## 2. System overview

```
React 18 + Vite + Tailwind  ──HTTP──▶  FastAPI (threadpool)  ──▶  SQLite (WAL)
        │                                   │
        │ /api, /files proxied by Vite       ├─ ai_engine        script generation (template or LLM)
        │                                   ├─ research_engine  Wikipedia / Wikimedia
        │                                   ├─ voice_engine     Edge TTS / eSpeak / silent
        │                                   ├─ video_engine     FFmpeg scene clips + assembly
        │                                   ├─ services         scenes, subtitles, music, visuals, SEO, jobs
        │                                   └─ youtube          OAuth + resumable upload
        └─ /files/* served statically from storage/
```

Two run modes, both real:

- **Dev:** `uvicorn main:app --app-dir backend` on `:8000` + `vite` on `:3000` with `/api` and `/files` proxied (`frontend/vite.config.ts`). Single-origin in the browser, so CORS is not needed for the dev preview.
- **Built:** `npm run build` then uvicorn serves `frontend/dist` and the API from one port (`backend/main.py`, SPA fallback).

Render work never runs in the request thread for long: `services/jobs.py` starts a daemon thread per render, writes progress into `render_jobs`, and the UI polls. Automation (`services/automation.py`) is a second background thread that chains the services and mirrors the render job's real percentage.

---

## 3. Backend inventory

### 3.1 Routers (88 handlers)

| Router | Prefix | Handlers | Purpose |
|---|---|---|---|
| `projects.py` | `/api/projects` | 8 | CRUD, duplicate, overview, activity |
| `research.py` | `/api/research` | 5 | generate, read, delete, sources |
| `scripts.py` | `/api/scripts` | 5 | generate, read, save, per-scene rewrite, TXT/DOCX export |
| `scenes.py` | `/api/scenes` | 7 | generate, CRUD, reorder, rewrite, timeline |
| `voice.py` | `/api/voice` | 11 | status, voices, preview, generate, pacing, speed, waveform, export |
| `media.py` | `/api/media` | 11 | visuals, upload, shots, per-scene look, music library/assign, audio list |
| `subtitles.py` | `/api/subtitles` | 4 | generate, read, save, export |
| `render.py` | *(no prefix)* | 13 | render, status, log, exports, retry, validate, open-folder, timeline, preflight |
| `thumbnail.py` | `/api/thumbnail` | 2 | generate, read |
| `seo.py` | `/api/seo` | 3 | generate, read, save |
| `youtube.py` | `/api/youtube` | 6 | status, connect, callback, disconnect, upload, uploads |
| `settings.py` | `/api/settings` | 7 | settings, environment, options, storage, cleanup, youtube setup |
| `dashboard.py` | `/api/dashboard` | 2 | stats, activity |
| `automation.py` | `/api/automation` | 4 | start, per-project, read, cancel |

### 3.2 Modules that matter most

- `core/timeline.py` — the single source of truth for segment start/end, crossfade overlap (0.6 s), intro/outro lengths and tail padding. Renderer, subtitle engine and editor timeline all consume it. This is the correct fix for the historical caption-drift bug and it is genuinely used (verified in `render.py` preflight/timeline and `subtitle_engine`).
- `video_engine/renderer.py` — per-scene clips with `zoompan` Ken Burns, content-hash scene cache, per-boundary dissolve clips, one concat, audio built by `adelay`+`amix` at absolute times, final mux with music, limiter, loudnorm and optional burned ASS.
- `video_engine/validate.py` — FFprobe validation (streams, codec, resolution, duration vs plan, loudness). This is why the app can honestly report "rendered" instead of guessing.
- `services/automation.py` — 11 real stages, cancellation checks, failure surfaced with the underlying error.
- `voice_engine/pacing.py` — chained `atempo` to fit narration to scene length within 0.85–1.20.

### 3.3 Data model (20 tables)

`users`, `projects`, `research_notes`, `research_sources`, `scripts`, `scenes`, `voiceovers`, `media_assets`, `scene_shots`, `subtitles`, `music_assets`, `render_jobs`, `automation_runs`, `exports`, `thumbnails`, `seo_metadata`, `youtube_accounts`, `youtube_uploads`, `application_settings`, `activity_log`.

Foreign keys are declared with `ON DELETE CASCADE`; WAL is enabled; `db.py` runs additive migrations on startup (`MIGRATIONS` list) so older projects keep working. Query helpers open one connection per operation, which is correct for the threadpool + render threads.

### 3.4 Storage

Root is `DOCUFLOW_STORAGE_DIR`, default `<repo>/storage`. Layout: `projects/project_%04d/{images,audio,subtitles,video,music}`, plus `media`, `voiceovers`, `exports`, `thumbnails`, `music`, `temp`, `fonts`, `logs`, `uploads`. Only the public folders are mounted (`main.py` `PUBLIC_FOLDERS`); the DB and secret key are never served, and `/files/temp/*` is explicitly 403.

---

## 4. Frontend inventory

17 routes, all mounted in `App.tsx`, all reachable from the sidebar in `Layout.tsx`:

| Route | Page | What it actually does | Backend calls |
|---|---|---|---|
| `/` | Dashboard | stats, pipeline state, recent projects, storage | `/api/dashboard` |
| `/new` | New Documentary | 3-step wizard | `/api/projects`, `/api/research/generate` |
| `/research` | Research Studio | sources + notes + timeline | `/api/research/*` |
| `/script` | Script Studio | generate/edit/save, per-scene rewrite | `/api/scripts/*` |
| `/scenes` | Scene Planner | CRUD, reorder, retime, rewrite | `/api/scenes/*` |
| `/voice` | Voice Studio | voices, preview, generate, pacing, speed, waveform | `/api/voice/*` |
| `/visuals` | Visual Library | per-scene visuals, upload, regenerate | `/api/media/visuals`, `/api/media/scene-image` |
| `/animation` | Animation Studio | per-scene motion, effect, transition, shot list | `/api/media/shots`, `/api/media/scene/{id}/look` |
| `/automation` | Automatic Production | start/poll/cancel real run | `/api/automation/*` |
| `/music` | Music Studio | bed library, per-scene mood, volume | `/api/media/music*` |
| `/editor` | Timeline Editor | preview, preflight, render, progress, export list | `/api/render/*`, `/api/exports/*` |
| `/subtitles` | Subtitle Editor | generate, edit SRT, style, export | `/api/subtitles/*` |
| `/thumbnail` | Thumbnail Studio | generate 1280×720 art | `/api/thumbnail/*` |
| `/seo` | SEO Studio | generate/edit metadata, chapters | `/api/seo/*` |
| `/publishing` | Export & Publishing | YouTube OAuth, approval gate, upload | `/api/youtube/*` |
| `/history` | Project History | search/filter/open/duplicate/delete | `/api/projects/*` |
| `/settings` | Settings | environment, providers, storage, cleanup | `/api/settings/*` |

No page was found with a dead control: every handler either calls an endpoint or mutates local form state that is submitted. There are no fabricated statistics — `Dashboard.tsx` renders only `/api/dashboard` values, and the only `Math.random()` in the app is a toast id in `store.tsx`.

---

## 5. What the render pipeline actually does (verified by reading the code and the stored validation reports)

1. **Per scene:** image → 2× upscale → `zoompan` Ken Burns → exact narration length + 0.75 s tail, audio muxed in. Cache key covers scene id, duration, shot list, image mtime, effects and overlays; a hit skips re-encoding (this is what makes retry/resume real).
2. **Multi-shot:** `motion.concat_shots` sequences the shot list, then the scene clip is built from that.
3. **Assembly:** `xfade` is *not* usable in this FFmpeg build ("current rate of 1/0 is invalid"), so boundaries are rendered as short dissolve clips, bodies are trimmed to exactly the planned length, and the result is concatenated once with the concat demuxer. Hard concat is the fallback.
4. **Audio:** narration is placed with `adelay` at absolute timeline positions and summed with `amix(... normalize=0)` — speech is never crossfaded, so words cannot be clipped at joins.
5. **Final mux:** music at low level, `alimiter`, `loudnorm I=-16`, optional burned ASS, faststart.
6. **Validation:** `validate.py` reads the finished file with FFprobe and checks file existence/size, container probe, H.264 video stream, AAC audio stream, duration vs plan, resolution match, and audio loudness (non-silent, non-clipping).

Stored evidence (SQLite `render_jobs`):

| Job | Project | Duration | Validation |
|---|---|---|---|
| 10 | 1 | 76.42 s | ok, planned 76.5 s (Δ0.1), mean −19.9 dB |
| 11 | 5 | 263.58 s | ok, planned 263.6 s (Δ0.0) |
| 12 | 5 | 263.58 s | ok, planned 263.5 s (Δ0.1) |
| 13 | 6 | 265.88 s | ok, planned 265.8 s (Δ0.1), mean −19.5 dB |

So the core claim of the README — real MP4s, real durations, real audio — holds.

---

## 6. Verification performed in this audit

| Check | Command | Result |
|---|---|---|
| Python test suite | `PYTHONPATH=backend .venv/bin/python -m pytest tests -q` | **76 passed, 1 failed** in 7.55 s |
| Failing test | `tests/test_e2e_blender.py::test_e2e_documentary_pipeline` | `Failed: Fixture "project" called directly` |
| TypeScript | `npx tsc --noEmit` | exit 0, no diagnostics |
| Production build | `npm run build` | exit 0, 2,190 modules, 730.69 kB JS (204.75 kB gzip) |
| API health | `GET /api/health` | 200, ffmpeg + ffprobe true |
| Dashboard | `GET /api/dashboard` | 200, 6 projects, 11 exports, 1,839.3 s video, 559 MB used |
| Environment | `GET /api/settings/environment` | 200, FFmpeg 7.0.2 detected, TTS `edge` available |
| Preflight | `GET /api/render/preflight/1` | 200, 6 scenes, 9 shots, 76.504 s planned, disk ok |
| Timeline | `GET /api/render/timeline/1` | 200, intro at 0.0–4.0, scene 1 at 3.4–16.366 |
| Exports | `GET /api/exports/1` | 200, 7.6 MB, 76.42 s, 1280×720 |
| Validation | `GET /api/render/13/validate` | 200, `ok: true` |

Not verifiable in this environment: Blender absent, Piper absent, no Google OAuth client, headless Linux (no OS file manager), Windows-specific paths.

---

## 7. Gap analysis against the requested product

| Requirement | Current state | Verdict |
|---|---|---|
| Topic → research → script → scenes → visuals → voice → animation → subtitles → music → render → MP4 | All stages exist and are wired into `/api/automation/start`; four validated films on disk | **Met, except animation (below)** |
| Piper TTS, Hindi + English, real files, duration sync, FFmpeg speed | Edge TTS (online) + eSpeak + silent only; `piper` is not referenced anywhere in the codebase | **Not met** |
| Blender Python automation, 3D scenes, camera/keyframes, maps/buildings/diagrams, per-scene render, real files | `backend/app/blender_background.py` (672 lines) exists and builds a full bpy scene, **but is imported only by a test**. No router, no renderer branch, no UI. `Animation.tsx` edits FFmpeg motion presets | **Not met — dead code** |
| Realistic pause/loading scenes | `set_loading_state` / `get_loading_progress` / `wait_for_loading` exist in the same unimported module; no UI consumer | **Not met** |
| Save generated files under `D:\DocuFlowAI` | Default is `<repo>/storage`; `DOCUFLOW_STORAGE_DIR` can override; no Windows default, no Settings control | **Partially met** |
| Every button real, honest status, retries | Buttons hit real endpoints; render and automation progress come from the job; retry resumes from cache | **Met** |
| Missing features labelled "coming soon" | No such labels; unimplemented capabilities are simply absent from the UI | **Met (by omission)** |
| 8 GB / integrated GPU performance | 720p default, 50–100 % resolution, `veryfast`, scene cache, temp cleanup, `loudnorm` once | **Met by design** |
| Professional human-designed UI | Functional but generic: gradient logo chip, gradient headline text, glow shadows, 17 flat nav items, uniform `rounded-2xl` cards on every page | **Not met — Phase 2** |
| Auth | Single seeded `users` row, no login, API unauthenticated | **Not implemented** (acceptable for local desktop; must be stated) |
| Required docs | Only `docs/STATUS.md` existed | **Now created** (this audit set) |

---

## 8. Design-system audit (input for Phase 2)

Current tokens (`tailwind.config.js`, `index.css`):

- Palette: `ink-950…ink-500` navy blacks, `gold-400/500` accent, `mint-400` unused.
- Type: Inter for UI, Playfair Display declared as `font-display` but barely used; headings 24–28 px.
- Surfaces: `.card` = `rounded-2xl` + `bg-ink-850/80` + `backdrop-blur`; `.input`/`.btn` = `rounded-xl`; primary button is gold-on-dark with a large colored shadow.
- Decoration: `.gradient-title` (white→gold gradient text), `.grain` dot overlay, `shadow-glow` gold halo, `animate-fade-up` toasts.

What makes it read as generated rather than designed:

1. **Gold gradient + glow** appears on the logo, titles and primary buttons — three competing emphasis treatments.
2. **Uniform card shells** everywhere: dashboard, settings and editors all use the same rounded, blurred panel, so hierarchy is carried only by text size.
3. **Flat 17-item navigation** with no grouping (Production / Assets / Publish / System), no counts, no stage progression.
4. **Accent overuse** — gold is used for headers, links, focus rings, chips and emphasis at once, so nothing is actually emphasized.
5. **Placeholder-quality empty states** (`"None selected"`, `"Create a project to begin"`) with no action or illustration of the next step.
6. **No studio identity** — no scene/slate motif, no timeline or film-strip language, nothing that says "documentary production tool".

Phase 2 targets: a restrained cinematic palette (single amber accent, graphite neutrals, one success/one danger), a 3-tier type scale with a display face used deliberately, squared 8–10 px radii for work surfaces and pill only for status, grouped sidebar with stage ordering, real empty states with a primary action, and page-specific layouts (timeline lanes, script column, slate cards) instead of one repeated grid.

---

## 9. Risk register

| Risk | Impact | Mitigation |
|---|---|---|
| Blender not installed on the user's PC | Animation stage fails | Detect at startup, show honest status, fall back to FFmpeg motion graphics (module already has the fallback) |
| Piper models absent | No offline neural voice | Model discovery + download instructions; keep Edge as default until models exist |
| 8 GB RAM + integrated GPU | Long renders, possible swapping | 720p default, low-poly/Eevee-only Blender, scene cache, one scene at a time, temp cleanup |
| Wikimedia/Openverse rate limits (HTTP 429) | Visual gaps | Throttle + retry (present in `visual_providers.py`), generated art fallback |
| YouTube OAuth absent | Publish blocked | Already gated and clearly explained in the UI |
| Unauthenticated API + `open-folder` shell call | Local privilege misuse if exposed | Keep bound to 127.0.0.1; guard `open-folder` to loopback; document single-user model |
| Uncommitted upgrade work on one branch | Loss of work | Commit at each milestone (see implementation plan) |

---

## 10. Conclusion

The foundation is real: a working FastAPI + SQLite backend, 88 honest endpoints, a renderer that produces validated MP4s, a scene cache that makes resume real, and a subtitle pipeline that shares one timeline with the renderer. That is more than most "AI video" demos can claim.

Three things stop it from being the requested product:

1. **Blender and loading states are dead code** — the most visible promised feature is unreachable.
2. **Piper TTS is missing** — narration is online-only today.
3. **The interface is functional but generic** — it does not yet look or feel like a designed studio.

Phase 2 (design system + all 16 pages) and Phase 3 (wire Blender, add Piper, fix the defects in `BUG_REPORT.md`) are planned in `docs/IMPLEMENTATION_PLAN.md`. No code has been modified in Phase 1.
