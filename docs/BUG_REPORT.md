# DocuFlow AI — Bug Report

**Date:** 2026-12-04
**Scope:** the working tree at branch `freebuff/251d11ac8be4ffc9a50252ac` (baseline commit `45f8c96` plus uncommitted upgrade work)
**Method:** static reading of every backend module and frontend page, the full test suite, a production build, and live probes against a running backend.

Severity scale:

- **Blocker** — the advertised feature cannot work at all.
- **Critical** — a core pipeline stage produces wrong or missing output.
- **High** — a requested capability is absent or a real defect users will hit.
- **Medium** — incorrect behaviour, misleading docs, or maintainability hazard.
- **Low** — cosmetic, hygiene, or robustness.

Nothing here is speculative: each item names the file/line area and the evidence.

---

## BUG-001 — Blender integration is unreachable dead code

**Severity:** Blocker
**Area:** `backend/app/blender_background.py`, `backend/app/api/*`, `frontend/src/pages/Animation.tsx`

**Evidence**

- `grep -rn "blender" backend/app --include=*.py` outside the two `blender_*.py` files returns nothing. No router, service or renderer imports the module.
- The only importer is `tests/test_e2e_blender.py`, and that test cannot run (see BUG-002).
- `Animation.tsx` never calls Blender: it reads `/api/media/shots` and writes per-scene `motion`, `effect`, `transition` through `PUT /api/media/scene/{id}/look`, which are FFmpeg `zoompan`/filter settings.

**Cause**
`blender_background.py` was written as a standalone module with a documented "integration" but was never wired into the render path, exposed over HTTP, or surfaced in the UI. The documentation artifact describing it as integrated is therefore inaccurate.

**Impact**
Every user-facing claim about 3D animation, characters, maps, cinematic cameras and Blender rendering is currently false for the shipped product.

**Fix**
1. Add `services/blender_engine.py` that wraps `blender_render_scene` with capability detection (`shutil.which("blender")`, `BLENDER_PATH`), per-scene output paths and a hard timeout.
2. Add routes: `GET /api/animation/status`, `POST /api/animation/scene/{scene_id}` (render one scene), `POST /api/animation/project/{project_id}` (queue all scenes), `GET /api/animation/{job_id}`.
3. Give `renderer._render_scene` a per-scene strategy: `blender` → fall back to FFmpeg clip on any failure, recording the reason in `render_jobs.scene_states`.
4. Replace the Animation page's motion-only controls with a real Blender panel (engine status, character preset, environment, camera move, render/retry per scene) plus the existing Ken Burns controls for the fallback path.

**Acceptance:** with Blender installed, a scene renders a real MP4 from a generated `.blend`/bpy script; without Blender, the same request returns an explicit "Blender not installed" status and the pipeline still completes through FFmpeg.

---

## BUG-002 — The end-to-end Blender test can never pass

**Severity:** Critical (it hides BUG-001)
**Area:** `tests/test_e2e_blender.py`

**Evidence**

```
FAILED tests/test_e2e_blender.py::test_e2e_documentary_pipeline
Fixture "project" called directly. Fixtures are not meant to be called directly
```

The test calls `project(client)` and `make_scene(...)` from `tests.conftest` as plain functions instead of requesting them as fixtures. It also posts to endpoints that do not exist:

- `POST /api/voice/generate/{project_id}` — the real route is `POST /api/voice/generate?project_id=...`
- `POST /api/media/visuals/{project_id}` — the real route is `POST /api/media/visuals?project_id=...`

**Cause**
The test was written against an imagined API, then never executed (the suite's one failure was tolerated).

**Impact**
The single test that claims to validate the Blender path has never validated anything, which is precisely why BUG-001 went unnoticed.

**Fix**
Rewrite as a proper pytest test using the `client`, `project` and `make_scene` fixtures, the real query-parameter routes, and `pytest.mark.skipif` for missing FFmpeg/Blender. Assert on the response shape and the produced file, not on printed output.

**Acceptance:** the test either passes or is explicitly skipped with a reason; no test calls a fixture directly.

---

## BUG-003 — Piper TTS is not implemented

**Severity:** High
**Area:** `backend/app/voice_engine/tts.py`, `backend/requirements.txt`, `.env.example`, Settings UI

**Evidence**
`tts.py` exposes exactly three providers: `edge` (Microsoft Edge online TTS), `espeak` (offline, only if `espeak-ng` is installed) and `silent`. `command -v piper` → not found. `grep -ri piper` over the repo returns nothing but prose. `.env.example` documents only `DOCUFLOW_TTS_PROVIDER=edge|espeak|silent`.

**Cause**
Never built. The README is honest about Edge TTS, but the product requirement asks for Piper with Hindi and English local voices.

**Impact**
Narration requires internet; there is no fully offline neural voice; no user-selectable local model.

**Fix**
1. Add a `piper` provider:
   - binary discovery (`piper`, `piper.exe`, `PIPER_PATH`),
   - model discovery under `storage/models/piper/*.onnx` plus `*.onnx.json`,
   - synthesis via `piper --model <onnx> --output_file <wav>` with text on stdin,
   - voice list derived from the models actually present (never invent voices),
   - honest `provider_status()` including per-language availability.
2. Add `GET /api/voice/models` and a Settings control for the model directory; do not auto-download models.
3. Keep Edge as the default when Piper models are absent; fall back in the existing `attempts` chain and report which provider produced each file.
4. Document the exact model files for one English and one Hindi voice in the README.

**Acceptance:** with a Piper model present, `POST /api/voice/preview` and `/api/voice/generate` produce a WAV that FFprobe reads, with `provider: "piper"`; with no model, status says so and Edge is used.

---

## BUG-004 — Storage is not rooted at `D:\DocuFlowAI`

**Severity:** High
**Area:** `backend/app/core/config.py`, `.env.example`, `frontend/src/pages/Settings.tsx`

**Evidence**
`STORAGE_DIR = _path_from_env("DOCUFLOW_STORAGE_DIR", ROOT_DIR / "storage")`. `.env.example` only *comments* `D:/DocuFlowAI/storage`. There is no UI control for the path (`/api/settings` accepts arbitrary keys, but no field exists and the path is resolved at import time). On a fresh Windows clone, all renders land on whichever drive the repo is on.

**Cause**
The Windows default was left as documentation instead of behaviour.

**Impact**
With 8 GB of RAM and a small system drive, a 5-minute 720p project plus scene cache (≈50–300 MB) and multiple exports can fill C:. The requirement explicitly asks for `D:\DocuFlowAI`.

**Fix**
1. At import time: if `DOCUFLOW_STORAGE_DIR` is unset and `os.name == "nt"` and `D:\` exists → default to `D:/DocuFlowAI/storage`.
2. Add `storage_dir` to `GET /api/settings/environment` (already returned) and a read-only display plus "open folder" in Settings, with the env var explained.
3. Add a documented migration step (`move storage, update .env`) rather than silently moving existing files.

**Acceptance:** on Windows with a D: drive, first run creates `D:\DocuFlowAI\storage`; the app reports the path in Settings → Environment.

---

## BUG-005 — Project status disagrees with its own render job

**Severity:** Medium
**Area:** `backend/app/services/jobs.py`, `backend/app/api/dashboard.py`

**Evidence**
Project 6 (`Japan history`): `status = 'failed'`, `progress = 100`, `final_video_path` points at `docuflow_0006_720p_24fps_13.mp4`. Job 13 is `completed` with validation `{"ok": true, "duration": 265.88}`. Job 14 is `failed` at `progress = 0`. The dashboard therefore lists a project that has a valid, validated film as pending/failed (`completed_projects: 5, pending_projects: 1`).

**Cause**
The failure path writes `projects.status = 'failed'` unconditionally, overwriting the status set by the earlier successful render; nothing reconciles project state with the newest *successful* export.

**Impact**
Users see "failed" next to a downloadable film; dashboard counts and any downstream "is this project done?" logic are wrong.

**Fix**
Derive display status from the latest successful export (`exports` row or `render_jobs.status='completed'`), keep the last error in a separate field/message, and only mark `failed` when no successful export exists. Add a one-off reconciliation at startup for existing rows.

**Acceptance:** project 6 reads `rendered` with the old error still visible in the job log, and dashboard counts become 6 completed / 0 pending.

---

## BUG-006 — Renderer header and README describe an implementation that no longer exists

**Severity:** Medium
**Area:** `backend/app/video_engine/renderer.py` (module docstring), `README.md` §5

**Evidence**
The docstring says clips are "joined with `xfade` (video only)" and the README says "`xfade` (video) **and** `acrossfade` (audio) using the same 0.6 s overlap". The code 80 lines below says the opposite: `_transition_clip` notes `xfade` is unusable ("current rate of 1/0 is invalid") and assembly goes through `_dissolve_join` → concat, with audio placed by `adelay` + `amix`.

**Cause**
The fix for the FFmpeg 7 `xfade` failure (and the switch away from `acrossfade`) was applied to code but not to the documentation above it.

**Impact**
The next maintainer will "fix" the docs by reintroducing a broken join, or distrust the whole file. It also makes the architecture section of the README wrong.

**Fix**
Rewrite the docstring and README §5 to describe dissolve-clip boundaries + single concat and the `adelay`/`amix` audio model, including *why* (constant-frame-rate requirement of `xfade`).

**Acceptance:** no file claims `xfade`/`acrossfade` is used for assembly; a reader can predict the exact FFmpeg graph.

---

## BUG-007 — Timing constant duplicated across modules

**Severity:** Medium
**Area:** `backend/app/voice_engine/tts.py` (`SCENE_TAIL_PAD = 0.75`), `backend/app/core/timeline.py` (`SCENE_TAIL_PAD = 0.75`)

**Evidence**
Both modules declare the same 0.75 s padding independently. `timeline.scene_duration()` adds it; `tts` adds it to the audio it produces. Any future edit to one value silently desynchronises narration length from planned scene length — the exact drift class `core/timeline.py` was created to eliminate.

**Cause**
The constant predates the shared timeline module and was not migrated.

**Impact**
Latent A/V drift; captions and cuts go out of sync by the difference per scene.

**Fix**
Import `SCENE_TAIL_PAD` (and any other overlap constant) from `core.timeline` in `voice_engine/tts.py`; add a unit test asserting the two consumers use the same value.

**Acceptance:** one definition of the constant in the codebase; a test fails if a duplicate literal is reintroduced.

---

## BUG-008 — Global loading state is thread-unsafe and unused

**Severity:** Medium
**Area:** `backend/app/blender_background.py` (`set_loading_state`, `_LOADING`, `wait_for_loading`)

**Evidence**
Module-level mutable dict guarded by nothing, plus `wait_for_loading()` which busy-waits on `time.sleep`. `grep` shows zero callers outside the module. Render and automation both run in background threads, so a shared global would race if it were ever used.

**Cause**
"Loading scene" support was implemented as a simulation inside an unwired module instead of being derived from real pipeline state.

**Impact**
No user-visible loading scenes; if wired as-is, concurrent renders would corrupt each other's progress.

**Fix**
Delete the global simulation. Drive loading UI from real state the app already has: `automation_runs.stage/progress`, `render_jobs.stage/progress`, and per-scene states. If a "hold" is genuinely wanted at a boundary (e.g. a Blender render pass), model it as a job field, not a module global.

**Acceptance:** no module-level mutable progress; the Animation/Automation pages show progress sourced from the database; two concurrent renders report independent percentages.

---

## BUG-009 — `open-folder` executes a local process with no loopback guard

**Severity:** Medium (security / robustness)
**Area:** `backend/app/api/render.py` `POST /api/render/{job_id}/open-folder`

**Evidence**
The handler runs `os.startfile` / `open` / `xdg-open` on a server path and is reachable from any client that can reach the API. The docstring says "local installs only" but nothing enforces it.

**Cause**
Local-desktop assumption not encoded in the handler.

**Impact**
If the user binds the API to `0.0.0.0` (e.g. to try it from a phone), a remote caller can cause the host to launch a file manager. Low real-world severity, but it is an unbounded side effect from an unauthenticated route.

**Fix**
Reject requests whose client host is not loopback (`request.client.host in {"127.0.0.1", "::1"}`), and keep the existing `opened: false` graceful result on headless systems.

**Acceptance:** a request with a non-loopback client returns 403; loopback still opens or reports `opened: false`.

---

## BUG-010 — Unauthenticated API presented without a stated trust model

**Severity:** Low (documentation / product honesty)
**Area:** `backend/main.py`, `backend/app/core/db.py` (`users` table), README

**Evidence**
A single `Local Producer` row is seeded; there is no login, session, token or per-user scoping. Every route is open. CORS allows the dev origins and any `*.style.dev` host by regex.

**Cause**
Desktop-first design; authentication was never in scope for v1.

**Impact**
Fine for a single-user local studio; unsafe if the port is exposed. The README does not say this explicitly.

**Fix**
State the trust model in README and Settings ("single-user local studio, bound to 127.0.0.1; do not expose"). Do not build auth unless the user asks — it is out of the requested scope.

**Acceptance:** documentation matches reality; no claim of access control exists anywhere.

---

## BUG-011 — Build artefact tracked in git; storage skeleton file deleted

**Severity:** Low (hygiene)
**Area:** `frontend/tsconfig.tsbuildinfo`, `storage/temp/.gitkeep`

**Evidence**
`git status` shows `M frontend/tsconfig.tsbuildinfo` and `D storage/temp/.gitkeep`. `.gitignore` ignores `dist/` and build output but not the tsbuildinfo, so every build dirties the tree.

**Cause**
Missing ignore rule; the temp skeleton file was removed during cleanup work.

**Impact**
Noisy diffs, risk of committing machine-specific build state, empty `storage/temp` missing from fresh clones (recreated by `ensure_dirs()`, so harmless but inconsistent with the other `!**/.gitkeep` rules).

**Fix**
Add `*.tsbuildinfo` to `.gitignore` and `git rm --cached frontend/tsconfig.tsbuildinfo`; restore `storage/temp/.gitkeep`.

**Acceptance:** `git status` is clean after a build.

---

## BUG-012 — Frontend page titles and navigation do not match the requested product structure

**Severity:** Low (naming / IA)
**Area:** `frontend/src/components/Layout.tsx`

**Evidence**
The requested pages are "Blender Animation Studio", "Timeline Editor", "Export and Publishing", "Visual Library". The app names them "Animation Studio", "Video Editor", "YouTube Publishing", "AI Visual Studio", and mixes them with "Automatic Production" in one flat 17-item list with no grouping.

**Cause**
Pages were added incrementally as features landed.

**Impact**
Users cannot tell that "Animation Studio" is supposed to be the Blender module, and the flat list hides the production order.

**Fix**
Group the sidebar by production stage (Plan → Write → Produce → Publish → System), rename pages to the requested names, and route "Animation" to the real Blender studio once BUG-001 is fixed.

**Acceptance:** navigation order matches the pipeline; every requested page name exists.

---

## BUG-013 — Built-in script and research output are formulaic

**Severity:** Low (quality, honestly disclosed)
**Area:** `backend/app/ai_engine/script_engine.py`, `research_engine/engine.py`

**Evidence**
The README and `docs/STATUS.md` both state this. The template writer never invents facts and budgets words from 142 wpm (EN) / 128 wpm (HI), which keeps duration honest but reads mechanically.

**Cause**
No LLM by default; deliberate choice to avoid paid APIs.

**Impact**
The films are accurate but not compelling prose unless the user connects Ollama.

**Fix**
Not a code defect. Phase 3 adds a visible Settings path and preflight note ("Local model not connected — script will be template-based"), plus optional Ollama guidance. No paid API is introduced.

**Acceptance:** the UI states which writer produced the script and how to improve it.

---

## BUG-014 — YouTube upload path is unverified

**Severity:** Low (blocked by credentials, correctly handled)
**Area:** `backend/app/api/youtube.py`, `frontend/src/pages/Publishing.tsx`

**Evidence**
`/api/youtube/status` reports configuration problems; the upload button requires `form.approved` and `status.connected`. There is no Google OAuth client in this environment, so the flow has never completed end-to-end.

**Cause**
Requires a user-owned Google Cloud OAuth client.

**Impact**
Publishing is the only stage that cannot be demonstrated.

**Fix**
No code change claimed. Keep the honest "not live-tested" label, document the exact OAuth setup, and test only after the user supplies client credentials.

**Acceptance:** none until credentials exist; the report must keep saying "not tested".

---

## BUG-015 — Automatic Production crashed at the scenes stage on every run

**Severity:** Critical
**Area:** `backend/app/services/automation.py`

**Evidence**
The first verification run (`automation_runs` id 3) failed at 26% with `error: 'content'`:

```
Production failed | err: 'content'
```

`script_engine.generate_script()` returns `{"script": <row>, "scenes": [...], "provider": ...}`
(the API route itself reads `result["script"]`), but automation treated the outer dict as the
row and called `script.get("word_count")` / `script["content"]`. The `KeyError` landed exactly at
the `scenes` stage, so **no automation run could ever reach narration or rendering**.

**Cause**
The automation service was written against an older flat return shape and the flow was never
executed end-to-end after `generate_script` changed.

**Impact**
High — "Automatic Production", the headline feature, was dead. Manual per-module runs still worked,
which is why the stored films exist.

**Fix**
Unwrap explicitly (`script = generated.get("script") or {}`), guard the content read, and record the
provider. Regression test added in `tests/test_automation_contract.py`.

**Verified:** run 4 completed all 11 stages — 6 scenes, 82.92 s narration, 22 subtitle cues,
91.72 s MP4, thumbnail and SEO (see `TEST_REPORT.md` §4.1).

---

## Summary

| Severity | Count | IDs |
|---|---|---|
| Blocker | 1 | 001 |
| Critical | 2 | 002, 015 |
| High | 2 | 003, 004 |
| Medium | 5 | 005, 006, 007, 008, 009 |
| Low | 5 | 010, 011, 012, 013, 014 |

Fixing 001–008 plus the design work is what turns this from a working prototype into the requested product. 009–012 are small, safe clean-ups. 013–014 are honesty items, not defects to paper over.

---

## Fix status (after implementation)

| Bug | Status | How it was verified |
|---|---|---|
| 001 Blender dead code | **Fixed** | `services/blender_engine.py` + `/api/animation/*` + renderer branch; script compiles as Python (`test_generated_script_is_valid_python`); engine status/API covered by tests. A real bpy render could not be executed here (no Blender binary) |
| 002 broken e2e test | **Fixed** | Rewritten with real fixtures/routes; `test_blender_render_produces_a_video` skips only when Blender is absent. Suite is now 100 passed, 1 skipped |
| 003 Piper missing | **Implemented, not render-verified** | `voice_engine/piper.py`, provider chain, `/api/voice/models`, Settings selector. Discovery/fallback covered by `test_piper.py`; no binary or models exist here, so no audio was produced |
| 004 storage default | **Fixed** | Windows defaults to `D:/DocuFlowAI/storage` when D: exists; Settings states it |
| 005 project status lies | **Fixed** | Failure path keeps `rendered` when an export exists + startup reconciliation. Project 6 now reads `rendered 100` |
| 006 stale render docs | **Fixed** | Renderer docstring and README §5 describe dissolve clips + `adelay`/`amix`; contract test guards the header |
| 007 duplicated constant | **Fixed** | `tts` imports `SCENE_TAIL_PAD` from `core.timeline`; `test_scene_tail_pad_has_one_definition` |
| 008 unsafe loading global | **Fixed** | Removed with the old generator; progress now comes from `animation_jobs`, one row per job |
| 009 open-folder guard | **Fixed** | Non-loopback clients get 403; `test_open_folder_is_local_only` |
| 010 unauthenticated API | **Documented** | Trust model stated in README/Settings; no auth added (out of scope) |
| 011 build artefacts | **Fixed** | `*.tsbuildinfo` ignored and untracked; `storage/temp/.gitkeep` restored |
| 012 navigation mismatch | **Fixed** | Sidebar grouped by stage; pages renamed to Blender Animation, Timeline Editor, Visual Library, Export & Publishing |
| 013 formulaic writing | **Open (by design)** | Disclosed in README/STATUS; optional Ollama path unchanged |
| 014 YouTube untested | **Open (blocked)** | No OAuth client; gate and status reporting unchanged |
| 015 automation crash | **Fixed** | Contract test + a full 11-stage run producing a validated 91.72 s film |
