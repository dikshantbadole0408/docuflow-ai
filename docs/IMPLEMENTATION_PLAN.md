# DocuFlow AI — Implementation Plan

**Companion to:** `docs/PROJECT_AUDIT.md`, `docs/BUG_REPORT.md`
**Constraint set:** Windows, 8 GB RAM, integrated graphics, small D: drive, free/open-source only, no paid APIs, no new project, no deletion of working features.
**Rule:** every milestone ends with a build, a typecheck, the test suite, and one commit. Nothing is marked done until a command output proves it.

---

## M0 — Audit (complete, no code changed)

**Deliverables:** this document set.

**Verification already run**

| Check | Result |
|---|---|
| `pytest tests -q` | 76 passed, 1 failed (`test_e2e_blender.py`, BUG-002) |
| `npx tsc --noEmit` | exit 0 |
| `npm run build` | exit 0, 2,190 modules, 730.69 kB (204.75 kB gzip) |
| Live API probes | health, dashboard, environment, preflight, timeline, exports, validate all 200 |

**No source file was modified.** `docs/` gained five files.

---

## M1 — Design system foundation (Phase 2, part 1)

**Goal:** one restraint-driven system that every page inherits, replacing the gradient/glow look described in the audit.

**Changes**

- `frontend/tailwind.config.js`: palette `graphite` (950 #0B0C0E → 700 #24262B), single accent `amber` 400 #E0A24A / 500 #C98A34, `slate` neutrals, semantic `success`/`danger`/`warning`. Radii: `sm 4px`, `md 8px`, `lg 12px`. Two shadows only (`panel`, `overlay`). Type scale 12/13/14/16/20/28/40 with `display` used only on the dashboard hero and page headers.
- `frontend/src/index.css`: remove `.gradient-title`, `.grain`, gold glow; define `.panel`, `.panel-head`, `.input`, `.btn-primary` (solid amber, no colored halo), `.btn-ghost`, `.btn-danger`, `.chip`, `.kbd`, `.stat`, `.empty-state`, focus ring `2px amber/60` on every interactive element.
- `frontend/src/components/ui.tsx`: rebuild `PageHeader` (eyebrow + title + subtitle + actions on one baseline), `Card` → `Panel` with optional header/footer, `Stat`, `EmptyState` (icon, title, one-sentence explanation, primary action), `StatusDot`, `Progress`, `Tabs`, `Toolbar`, `ConfirmDialog`. Keep the existing exported names where pages already import them, add the new ones.
- Accessibility: amber on graphite ≥ 7:1 for body text, ≥ 4.5:1 for muted; visible focus everywhere; `prefers-reduced-motion` disables `fade-up`.

**Files:** `frontend/tailwind.config.js`, `frontend/src/index.css`, `frontend/src/components/ui.tsx`.

**Acceptance**
1. `npm run build` and `tsc --noEmit` pass.
2. No page imports a removed class (grep for `gradient-title`, `shadow-glow`, `grain`).
3. Contrast checked with a computed-ratio script for the six text/background pairs actually used.

**Commit:** `Establish a restrained studio design system (palette, type scale, panels, empty states)`

---

## M2 — Studio shell and navigation (Phase 2, part 2)

**Goal:** the app stops looking like a generic dashboard.

**Changes**

- `Layout.tsx`: sidebar grouped by stage — **Plan** (Dashboard, New Documentary, Research), **Write** (Script, Scene Planner), **Produce** (Blender Animation, Voice, Visual Library, Timeline Editor, Subtitles, Music), **Publish** (Thumbnail, YouTube SEO, Export & Publishing), **System** (History, Settings). Stage group labels in 11 px uppercase with a hairline rule. Active item: left 2 px amber bar + `graphite-800` fill, no glow.
- Top bar: project selector as a real combobox with language/duration subtext, a compact pipeline stepper (Research → Script → Scenes → Voice → Visuals → Render) that links to the relevant page, and one primary action contextual to the current stage.
- Header height 56 px, content max-width 1440 px, consistent 24/32 px gutters.
- Mobile: off-canvas sidebar with a stage-ordered accordion; no layout shift.

**Files:** `frontend/src/components/Layout.tsx`, `frontend/src/App.tsx` (route names/order), `frontend/src/lib/store.tsx` (active-stage derivation).

**Acceptance:** every requested page name exists and is reachable; keyboard tab order follows visual order; build + typecheck pass.

**Commit:** `Restructure navigation around the production pipeline and rebuild the app shell`

---

## M3 — Page-by-page redesign (Phase 2, part 3)

**Goal:** each of the 16 requested pages gets a layout that fits its job, not a repeated grid.

| Page | Layout decision |
|---|---|
| Dashboard | single hero strip (active project + next action), 4 real KPIs (no invented numbers), pipeline board with per-stage state, recent projects table, storage bar |
| New Documentary | 3-step form with a persistent right-hand summary card; inline validation, no modal |
| Research | two columns: source list (URLs, licence) / notes with confidence chips and a year timeline |
| Script | serif reading column at 68 ch, scene markers in the gutter, word/second budget meter |
| Scene Planner | timeline lanes per scene with drag handles, duration in/out, inline narration editor |
| Blender Animation | slate preview area, engine status, character/environment/camera controls, per-scene render queue with real progress |
| Voice | voice table with waveform strips, pacing column (needs / fits / cannot fit), per-scene regenerate |
| Visual Library | contact sheet with licence badges, per-scene assignment, upload drop zone |
| Timeline Editor | ruler + tracks (video/voice/music/subtitle), preflight checklist, render panel with real job log |
| Subtitle Editor | monospace cue table synced to a player, style panel, SRT/VTT export |
| Music | bed library with play previews, per-scene mood matrix, level meter |
| Thumbnail | 1280×720 canvas, headline/subtext controls, version list |
| YouTube SEO | copy-first layout: title/description/tags with character counters, chapter list from real timings |
| Export & Publishing | export table (validated MP4s), then the OAuth/publish card with the approval gate |
| Project History | dense table with search, status filter, duplicate/delete, JSON export |
| Settings | sections: Environment, Voice, Rendering, Storage, Providers — each with a status dot and an explanatory line |

**Files:** all 17 page components plus `lib/format.ts` for shared formatters.

**Acceptance:** every page renders with a real project loaded and with no project selected (empty state, one primary action); no page shows a number it did not receive from the API; build + typecheck pass.

**Commit:** `Redesign all studio pages around their production task`

---

## M4 — Wire Blender for real (fixes BUG-001, BUG-008)

**Goal:** the Blender module becomes reachable, honest and optional.

**Changes**

1. `backend/app/services/blender_engine.py`
   - `status()` → `{installed, path, version, eevee, error}` via `blender --version` with a 10 s timeout.
   - `render_scene(project, scene, out_path, options)` → writes a generated bpy script, runs `blender -b --python <script>`, enforces timeout, probes the output, returns `{ok, path, seconds, engine, error}`.
   - `render_project(project, scenes, job_id)` → sequential, resumable (skip existing valid clips), records per-scene state.
2. `backend/app/blender_background.py`: remove the global `_LOADING` simulation and `wait_for_loading`; keep script generation, character presets, environment builders, camera orbit and three-point lighting; take all parameters explicitly.
3. `backend/app/api/animation.py`: `GET /api/animation/status`, `POST /api/animation/scene/{scene_id}`, `POST /api/animation/project/{project_id}`, `GET /api/animation/job/{job_id}`, `DELETE /api/animation/scene/{scene_id}`. Registered in `api/__init__.py`.
4. `backend/app/video_engine/renderer.py`: scene clip strategy. When a Blender clip exists and matches the planned duration, use it; otherwise render the FFmpeg Ken Burns clip. Record the chosen engine and any fallback reason in `render_jobs.scene_states`.
5. Migration: `scenes.render_engine TEXT DEFAULT 'ffmpeg'`, `scenes.blender_options TEXT DEFAULT '{}'`, `scene_shots.render_engine`.
6. Frontend `Animation.tsx`: engine banner (installed / not installed with the exact install line), character preset (academic / space / historical / scientific / generic), environment (auto-detected from topic, overridable), camera move, per-scene render button with real progress polling and retry, and a clear "FFmpeg fallback will be used" note when Blender is missing.

**Acceptance**
- With Blender installed: one scene produces a real MP4 that FFprobe reads, visible in the UI, and the full render uses it.
- Without Blender: status says so, the button is disabled with the reason, the pipeline still renders through FFmpeg.
- Two concurrent scenes report independent progress (BUG-008).

**Commit:** `Integrate Blender as a real per-scene animation engine with verified FFmpeg fallback`

---

## M5 — Piper TTS (fixes BUG-003)

**Goal:** fully offline neural narration for English and Hindi.

**Changes**

1. `voice_engine/piper.py`: binary + model discovery, per-language voice list from `*.onnx`/`*.onnx.json`, synthesis to WAV, clear errors.
2. `voice_engine/tts.py`: add `piper` to `attempts` and to `provider_status()`; keep Edge default when no model exists; return `provider` per file so the UI can show what actually spoke.
3. `GET /api/voice/models` → models found, languages, sizes.
4. Settings: voice engine selector (Piper / Edge / eSpeak), model directory display, "test voice" using the existing preview endpoint.
5. Docs: exact model filenames for one English and one Hindi voice, where to put them, licence note.

**Acceptance:** with a model present, preview and full narration produce WAVs with `provider: "piper"`, correct duration, and scenes re-timed from measured audio. Without a model, status is honest and Edge still works.

**Commit:** `Add Piper TTS with offline English and Hindi voices`

---

## M6 — Pipeline correctness fixes (BUG-004…BUG-009, BUG-011)

Small, individually verifiable:

- **004** Windows storage default `D:/DocuFlowAI/storage` when D: exists; Settings shows the path.
- **005** derive project status from the latest successful export; startup reconciliation for existing rows.
- **006** rewrite the renderer docstring + README §5 to match dissolve-clip + `adelay`/`amix`.
- **007** single `SCENE_TAIL_PAD` imported from `core/timeline.py`; regression test.
- **009** loopback guard on `open-folder`.
- **011** ignore `*.tsbuildinfo`, untrack it, restore `storage/temp/.gitkeep`.

**Acceptance:** after fixes, project 6 shows `rendered`; preflight/timeline numbers unchanged (the fix must not alter timing); test suite green.

**Commit:** `Fix storage default, project status, timeline constants and local-only actions`

---

## M7 — Test suite repair and coverage (BUG-002, plus the gaps the audit exposed)

**Changes**

1. Rewrite `tests/test_e2e_blender.py` with real fixtures and routes; skip cleanly when Blender/FFmpeg are absent.
2. New `tests/test_blender_engine.py`: status shape, script generation contains camera/keyframes/character, fallback path returns a reason, per-scene progress isolation.
3. New `tests/test_piper.py`: discovery with a fake model dir, honest absence, provider selection order.
4. Extend `tests/test_video_engine.py`: assert the join uses dissolve clips + concat (not `xfade`), and that the same `SCENE_TAIL_PAD` is used in both modules.
5. Extend `tests/test_api.py`: `/api/animation/status`, `/api/voice/models`, loopback guard, export-driven project status.

**Acceptance:** `pytest tests -q` reports 0 failures and only explicit skips with reasons; every new test fails if its fix is reverted (spot-check one).

**Commit:** `Repair the end-to-end test and cover Blender, Piper and the timeline constants`

---

## M8 — Documentary verification and performance pass (Phase 5/6)

**Changes / measurements**

1. Produce one 1-minute English film and one 1-minute Hindi film end-to-end through `/api/automation/start` on this machine.
2. Record wall-clock time, peak RSS, output size and validation report for each.
3. Confirm 720p default, `veryfast`, scene cache hit rate on retry, and that `storage/temp` is cleaned.
4. Confirm `render_jobs.scene_states` shows per-scene engine and duration.
5. Document the numbers in `TEST_REPORT.md`; do not claim a speedup without them.

**Acceptance:** two validated MP4s on disk with FFprobe-declared durations within 0.2 s of plan, and measured peak memory under 1.5 GB.

**Commit:** `Verify end-to-end documentary output and record measured performance`

---

## Sequencing and risk

```
M1 → M2 → M3            (design; frontend only, no pipeline risk)
M4 → M5                 (features; additive, each behind a capability check)
M6                      (correctness; small diffs, each with a test)
M7 → M8                 (proof; measures what M1–M6 changed)
```

- M1–M3 touch only presentation; the renderer is untouched until M4.
- M4 and M5 are both optional at runtime: missing Blender or missing Piper models degrade to the current, already-working path.
- M6 must not change any timing constant value — only where it is defined. Preflight for project 1 must still report 76.504 s after the change.
- Nothing is pushed to `main`, and no history is rewritten. Each milestone is one commit on the feature branch, with results written to `docs/AI_WORK_LOG.md`.
