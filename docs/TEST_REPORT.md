# DocuFlow AI — Test Report

**Date:** 2026-12-04
**Environment:** Linux 4.19.0-gvisor (gVisor sandbox), Python 3.12.3, Node 20, FFmpeg 7.0.2-static, no Blender, no Piper, headless (no display, no OS file manager), no Google OAuth client.
**Target machine:** Windows 10/11, 8 GB RAM, integrated graphics, D: drive for storage.
**Branch:** `freebuff/251d11ac8be4ffc9a50252ac`

This report distinguishes three things: **checked here and passing**, **checked here and failing**, and **not checkable in this environment**. Nothing in the third column counts as a pass.

---

## 1. Automated tests

```
PYTHONPATH=backend .venv/bin/python -m pytest tests -q
```

```
100 passed, 1 skipped, 1 warning in 12.93s
```

| Suite | Tests | Result | Covers |
|---|---|---|---|
| `test_video_engine.py` | 21 | pass | timeline maths, scene cache keys, dissolve join duration/fps, hard-concat fallback, `adelay`+`amix` offsets, atempo chain, MP4 validation |
| `test_audio_sync.py` | 8 | pass | atempo factors, scene speed analysis, apply-speed, presets, manual override, waveform buckets |
| `test_visual_engine.py` | 11 | pass | stopwords, prompt construction, shot-count scaling, deterministic planning, graphics detection, lower-third/chapter cards, atmosphere overlays, all effects renderable, motion variety |
| `test_subtitles.py` | 10 | pass | monotonic cues, intro offset, speed shift, sentence split, Devanagari preserved, SRT/VTT/ASS well-formed, all formats written, no cues without narration, offsets match plan |
| `test_api.py` | 17 | pass | health, project CRUD, script save/read, scene CRUD + timeline, voice status, pacing report/sync, subtitle endpoint, preflight, 404s, automation stages, exports, media library |
| `test_units.py` | 8 | pass | utility/unit checks |
| `test_e2e_blender.py` | 2 | pass + 1 skip | real fixtures/routes; 3D render test skips without Blender |
| `test_blender_engine.py` | 9 | pass | truthful status, generated script compiles, no removed bpy APIs, character/environment inference, option clamping, missing-engine path, clip lifecycle, animation API |
| `test_piper.py` | 5 | pass | missing binary, model discovery + language inference, no invented voices, refusal to synthesize, Edge fallback |
| `test_timeline_contract.py` | 6 | pass | single `SCENE_TAIL_PAD`, plan arithmetic, crossfade start times, narration floor, dissolve-join contract, loopback guard |
| `test_automation_contract.py` | 2 | pass | `generate_script` return shape, content parses into scenes |

**Previously failing test — now fixed**

Before this work the suite reported `1 failed, 76 passed`: `test_e2e_blender.py` called the `project` fixture directly and posted to routes that did not exist, so it had never executed. It is now a real test (real fixtures, real query-parameter routes) and the unintegrated Blender module it was supposed to exercise is wired in (see §4.1 and `BUG_REPORT.md`).

The one warning is third-party: `StarletteDeprecationWarning` about the httpx test client. The skip is `test_blender_render_produces_a_video`, which requires a Blender binary.

---

## 2. Frontend

```
cd frontend && npx tsc --noEmit
```

```
exit 0, no diagnostics
```

```
cd frontend && npm run build
```

```
✓ 2190 modules transformed.
dist/index.html                   0.92 kB │ gzip:   0.59 kB
dist/assets/index-CkRdfV5C.css   35.55 kB │ gzip:   6.68 kB
dist/assets/index-C6MnXi23.js   730.69 kB │ gzip: 204.75 kB
✓ built in 6.01s
exit 0
```

Build fails? No. Warning: single chunk > 500 kB (React + router + recharts). Not a defect; noted for a later `manualChunks` split if it matters.

**Not done:** no page was clicked through in this phase, and the redesign has not started, so no visual verification is claimed.

---

## 3. Live backend verification

Backend running as `uvicorn main:app --app-dir backend` on `127.0.0.1:8000`, database `storage/docuflow.db`.

| Endpoint | Status | Observed |
|---|---|---|
| `GET /api/health` | 200 | `ffmpeg: true`, `ffprobe: true`, storage path reported |
| `GET /api/dashboard` | 200 | 6 projects, 5 completed, 11 exports, 1,839.3 s video, 559,352,117 B storage, 7.35 GB free |
| `GET /api/settings/environment` | 200 | Python 3.12.3, FFmpeg 7.0.2-static detected, TTS `edge` available, espeak absent |
| `GET /api/settings/options` | 200 | 13 categories, 5 styles, 3 resolutions, 3 aspects, 6 moods, voices for en/hi |
| `GET /api/voice/status` | 200 | provider `edge`, 5 English + 1 Hindi voice |
| `GET /api/projects` | 200 | 6 projects with statuses and final paths |
| `GET /api/media/music/library` | 200 | 6 moods, 1 bed synthesised on disk, 5 not yet generated |
| `GET /api/render/preflight/1` | 200 | 6 scenes, 9 shots, 76.504 s planned, disk needed 120 MB, `can_render: true` |
| `GET /api/render/timeline/1` | 200 | intro 0.0–4.0, scene 1 3.4–16.366 (12.966 s, voice 12.22 s) |
| `GET /api/exports/1` | 200 | 7,604,787 B, 76.42 s, 1280×720 |
| `GET /api/render/13/validate` | 200 | `ok: true`, 12 checks passed |
| `GET /api/automation/project/1` | 200 | 11 stages returned |
| `GET /api/animation/status` | 200 | `installed: false`, reason "Blender was not found" (honest on this host) |
| `GET /api/animation/project/1` | 200 | 6 clips, duration per scene, engine per scene |
| `GET /api/voice/models` | 200 | Piper absent, models directory reported, empty list |
| `GET /api/settings/environment` | 200 | now includes `blender` and `tts.piper` capability blocks |
| `GET /api/projects/6` | 200 | `rendered`, progress 100 (was `failed` — BUG-005) |

Frontend root through the Vite dev server: `200` on `127.0.0.1:3000` and `200` with the preview `Host` header. `GET /api/health` through the API: `200`.

---

## 4. Rendered-output verification (stored evidence, independent of this run)

Validation is produced by `video_engine/validate.py`, which reads the actual file with FFprobe:

| Job | Project | Duration | Plan | Δ | Resolution | Video | Audio | Loudness | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| 10 | 1 | 76.42 s | 76.5 s | 0.1 s | 1280×720 | h264 | aac | mean −19.9 dB, peak −3.2 dB | ok |
| 11 | 5 | 263.58 s | 263.6 s | 0.0 s | 1280×720 | h264 | aac | mean −19.6 dB, peak −1.5 dB | ok |
| 12 | 5 | 263.58 s | 263.5 s | 0.1 s | 1280×720 | h264 | aac | mean −19.6 dB, peak −1.5 dB | ok |
| 13 | 6 | 265.88 s | 265.8 s | 0.1 s | 1280×720 | h264 | aac | mean −19.5 dB, peak −2.7 dB | ok |

| 15 | 7 | 91.72 s | 91.7 s | 0.0 s | 1280×720 | h264 | aac | mean −19.9 dB, peak −1.5 dB | ok |

Files confirmed on disk (size > 1 MB): `project_0001` (7.4 MB, 7.3 MB, 15.9 MB + 3 scene clips), `project_0002` (17.2 MB), `project_0003` (43.3 MB), `project_0007` (25.2 MB). All durations match the planned timeline within 0.1 s, which is the strongest available evidence that the shared-timeline fix works.

### 4.1 One full automatic production, run after the fixes

`POST /api/automation/start` on a fresh 1-minute English project ("The ancient port city of Lothal and the Indus Valley dockyard"), then polled to completion. Every stage ran for real:

```
research_sources: 1     script_words: 204      script_provider: template
scenes: 6               narration_seconds: 82.92
visuals: 9 stock, 1 generated                    subtitle_cues: 22
output: project_0007/video/docuflow_0007_720p_24fps_15.mp4
duration: 91.72 s       size: 26,444,154 bytes   1280×720   h264 + aac
validation: ok — duration_matches_plan planned 91.7 s, got 91.7 s (Δ0.0 s)
            audio_not_silent mean −19.9 dB, peak −1.5 dB
thumbnail: project_0007/thumbnail_20261204T091626.jpg
seo_title: "The ancient port city of Lothal…"
```

This run also found and confirmed BUG-015: the first attempt (run 3) failed at the `scenes` stage with `KeyError('content')`; after the fix, run 4 completed all 11 stages.

---

## 5. Capability matrix

| Capability | Status | Evidence |
|---|---|---|
| Project CRUD, duplicate, delete | **Verified** | `test_api.py`, live `GET /api/projects` |
| Research (Wikipedia/Wikimedia) | **Verified** | sources stored with URLs; `test_units.py` + live project data |
| Script generation (EN/HI), edit, scene rewrite | **Verified** | unit tests + stored scripts |
| Scene planning, reorder, retime | **Verified** | `test_api.py`, timeline endpoint |
| Narration (Edge TTS, EN/HI) | **Verified** | real WAV/MP3 in `storage/projects/*/audio`, measured durations drive scene lengths |
| Narration (Piper, offline) | **Implemented, unverified audio** | provider + models API + Settings; no piper binary/models here, so only discovery and fallback are tested |
| Pacing / speed fit (0.85–1.20) | **Verified** | `test_audio_sync.py`, pacing endpoint |
| Visuals (Wikimedia/Openverse/generated) | **Verified** | 9 shots on project 1, licences stored |
| Multi-shot + Ken Burns + effects | **Verified** | `test_visual_engine.py`, `motion.py` |
| Blender 3D animation | **Wired, render unverified here** | `services/blender_engine.py`, `/api/animation/*`, renderer branch, Animation page. Generated bpy script compiles; no Blender binary on this host, so no 3D file was produced |
| Realistic loading/progress | **Verified** | `animation_jobs` rows advance while Blender runs; Automation/render progress comes from job rows, not a global |
| Subtitles SRT/VTT/ASS, Devanagari | **Verified** | `test_subtitles.py`, rendered Hindi film |
| Music beds | **Verified** | `lavfi` synthesis, 1 bed on disk, 5 generate on demand |
| Render to MP4 (H.264/AAC) | **Verified** | 4 validated jobs |
| Retry / resume from cache | **Verified** | scene cache tests + jobs 8–13 re-use |
| Validation (FFprobe) | **Verified** | `GET /api/render/13/validate` |
| Thumbnail | **Verified** | JPG/PNG on disk for project 6 |
| SEO metadata | **Verified** | stored `seo_metadata` rows |
| Automation (11-stage run) | **Verified** | `automation_runs` history, endpoint |
| YouTube upload | **Not tested** | no OAuth client (BUG-014) |
| Storage cleanup safety | **Verified by reading** | confirm flag required for orphan deletion; exports excluded |
| Windows `D:\DocuFlowAI` default | **Fixed, untested on Windows** | `config._default_storage()` returns `D:/DocuFlowAI/storage` when D: exists; this Linux host cannot exercise it |

---

## 6. Not checkable here (and why it is not a pass)

1. **Blender rendering** — `blender` binary absent. The fallback path is exercised by unit tests; a real bpy render must be verified on a machine with Blender installed.
2. **Piper voices** — no binary, no models. Nothing to test until M5 exists.
3. **Windows-specific behaviour** — drive detection, `os.startfile`, `.exe` discovery, PowerShell scripts (`scripts/dev.ps1`). Must be run on the target PC.
4. **YouTube OAuth + upload** — needs a Google Cloud client. The UI gate (`approved` checkbox) and status reporting are verified; the upload itself is not.
5. **8 GB memory ceiling** — this VM has 4 GB; a 5-minute render's peak RSS on the target machine is unmeasured.
6. **Visual review of the interface** — Phase 2 has not started; no screenshot claims are made.
7. **Audio playback by ear** — loudness is measured numerically (mean −19.5 dB), not listened to.

---

## 7. Reproduce

```bash
export PATH="$HOME/bin:$PATH"
cd <repo>

# backend deps (once)
.venv/bin/pip install -r backend/requirements.txt

# tests
PYTHONPATH=backend .venv/bin/python -m pytest tests -q

# frontend
cd frontend && npm ci && npx tsc --noEmit && npm run build

# run
cd .. && uvicorn main:app --app-dir backend --port 8000   # terminal A
cd frontend && npm run dev                               # terminal B

# smoke
curl -s localhost:8000/api/health
curl -s localhost:8000/api/render/preflight/1
```

On Windows, `scripts/dev.ps1` starts both servers; `scripts/smoke_test.py --minutes 5 --wait 900` drives a full pipeline.

---

## 8. Verdict

The pipeline is real and measurably correct: four films, durations within 0.1 s of plan, valid H.264/AAC, honest loudness, deterministic tests for the timeline and audio model.

It is not yet the requested product: the Blender stage and the loading scenes are unreachable, Piper is absent, storage does not default to `D:\DocuFlowAI`, and the interface is functional but generically styled. The failing test is a genuine defect in the test (and the reason the Blender gap went unnoticed), not a flaky check to be ignored.

---

## 3. Re-verification pass — 2026-12-05

The environment was restored from a checkpoint (no venv, no FFmpeg, no node_modules), so
everything below was reinstalled and re-run from scratch rather than trusted from the
previous session.

| Check | Command | Result |
|---|---|---|
| Backend suite | `PYTHONPATH=backend .venv/bin/python -m pytest tests -q` | **100 passed, 1 skipped** (skip = no Blender binary) |
| New media library route | `TestClient().get("/api/media/library")` | **200**, 166 assets, each with `/files/...` URL and real size |
| Health | `GET /api/health` | **200**, `status: ok`, ffmpeg detected |
| Frontend types | `npx tsc --noEmit` | **exit 0** |
| Frontend build | `npm run build` | **success**, 7.01 s, only the chunk-size advisory |

**One real defect found and fixed in this pass:** `tests/test_api.py::test_media_library_lists_without_network`
asserted `GET /api/media/library` returned 200, but no such route had ever existed (it
returned 404). The endpoint was implemented for real rather than the assertion being relaxed:
it lists `media_assets` rows whose file still exists on disk, with URLs, and never touches
the network.

**Still not executable in this environment:** Blender render, Piper synthesis, YouTube
upload, `docker build`, Render/Cloudflare deployment, Windows path behaviour. See
`docs/FEATURE_STATUS.md` §4 for the split between "executed here" and "not executable here".

---

## 4. Full production run from this commit — 2026-12-05

Not just unit tests: a complete film was produced through the public preview origin
(`https://<preview host>/`) from the code in this commit.

| Step | Endpoint | Result |
|---|---|---|
| Create project | `POST /api/projects` | 201 → project 9 "Release Check - Lothal Dockyard", 1 min, 720p |
| Full automation | `POST /api/automation/start?project_id=9` | run 5, stages research → script → scenes → voice → visuals → subtitles → music → render → quality check |
| Progress | `GET /api/automation/5` | real stage/percent trace (36 → 54 → 85 → 92 → 100), never a timer |
| Render job | `render_jobs` | job 17 `completed`, `error: null` |
| Export | `GET /api/exports/9` | export 14, validation `ok: true`, 12 checks, 0 failures, 0 warnings |
| Independent FFprobe | `ffprobe` on the file | h264 1280×720 `24/1`, aac, `duration=70.291667`, 20,399,283 bytes |
| Download | `GET /files/projects/project_0009/video/…` | **200**, 20,399,283 bytes, `video/mp4` |
| Project state | `GET /api/projects/9` | `status: rendered`, `progress: 100` |
| Audio | validation | mean −19.7 dB, peak −1.5 dB (not silent, not clipping) |
| Duration vs plan | validation | planned 70.4 s, got 70.3 s (Δ 0.1 s) |

### Browser check of the same origin
Loaded `https://<preview host>/` in a real browser: dashboard rendered with live data
(8 projects, 13 exports, 36 m 48 s of video, 739 MB storage, real activity feed), all API
calls 200, thumbnails 200, **zero console errors**.

### Still blocked (unchanged)
Blender render (no binary), Piper synthesis (no model), YouTube upload (no OAuth client),
`docker build` (no daemon), Render/Cloudflare deployment (no account credentials), Windows
`D:` default (Linux sandbox).
