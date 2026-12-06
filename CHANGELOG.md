# Changelog

All notable changes to DocuFlow AI are recorded here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

> **Tag status:** `1.0.0` is the version of the code in this repository. The git tag and GitHub
> release are created when the repository is published, so this file does not claim a release that
> does not exist yet.

## [Unreleased]

### Added

- `GET /api/media/library` — an offline, cross-project asset listing used by the Visual Library. It
  filters out rows whose file has been deleted from disk.
- Ten real screenshots of the running studio in `assets/screenshots/`, plus the logo and repository
  banner in `assets/branding/`.
- `docs/database/` — schema (21 tables), generated ER diagram, migration and seed guidance, backup and
  restore procedure; `docs/api/API_REFERENCE.md` — all 98 operations, generated from the OpenAPI the
  server serves.
- `scripts/generate_docs.py` (`make docs`) regenerates the schema, ER and API documents from the live
  database and the running application, so they cannot drift from the code.
- `scripts/seed_demo.py` (`make seed`) creates one example project through the public HTTP API without
  duplicating it on a second run.

## [1.0.0] — 2026-12-05

First complete, tested build of the studio: a topic goes in, a validated MP4 comes out.

### Added

- **Production pipeline** — research → script → scenes → narration → visuals → subtitles → music →
  FFmpeg render → thumbnail → SEO, plus an `Automation` runner that chains eleven stages in the
  background with per-stage progress read from real job records.
- **Research engine** — keyless Wikipedia REST plus Wikimedia Commons, storing sources with URLs,
  retrieval dates and a reliability note.
- **Script engine** — English and Hindi documentary writer, duration-budgeted from measured
  words-per-minute, with manual edits marked `user-edited` and never overwritten.
- **Scene planner** — editable timeline; scene durations are recalculated from the measured audio
  rather than the plan.
- **Voice** — Edge TTS narration (verified with `en-US-GuyNeural` and `hi-IN-MadhurNeural`), plus a
  Piper provider that refuses to synthesise and names the missing model instead of failing vaguely,
  and an eSpeak/silent fallback chain.
- **Visuals** — Wikimedia/Openverse first, local generated title art as fallback, manual upload,
  licence and credit stored per asset.
- **Subtitles** — SRT, VTT and ASS from measured narration timing, Devanagari preserved, burn-in
  offset for the intro card.
- **Music** — six moods synthesised locally with FFmpeg `lavfi`, so every bed is royalty-free by
  construction.
- **Renderer** — per-scene clips with Ken Burns motion, dissolve clips at the boundaries, hard
  concat, absolute-positioned narration (`adelay` + `amix`), `loudnorm` to −16 LUFS, optional
  burned subtitles and watermark, then FFprobe validation stored with the job.
- **Blender engine** — procedural set, character, camera move and three-point rig script generation,
  render jobs with clip lifecycle, EEVEE with Cycles CPU fallback.
- **YouTube publishing** — OAuth 2.0 with a resumable upload and an explicit per-upload approval
  gate; tokens encrypted at rest with a local Fernet key.
- **Frontend** — fourteen studio screens with a typed API client and no dead controls.
- **Operations** — SQLite with WAL and idempotent migrations, background job tables, startup
  reconciliation, per-request logging, environment capability report, storage usage and temp cleanup.
- **Repository** — MIT licence, CI (Python 3.11/3.12 with FFmpeg, frontend typecheck and build),
  multi-stage Dockerfile, Render blueprint, Cloudflare tunnel helper, issue and PR templates,
  Dependabot, this changelog, and the audit/status/test/deployment documentation in `docs/`.

### Changed

- Renderer avoids FFmpeg's `xfade` for scene joins: this build rejects the intermediate stream
  ("The inputs needs to be a constant frame rate; current rate of 1/0 is invalid"), so boundaries
  are rendered as separate dissolve clips and concatenated once.

### Fixed

- `GET /api/media/library` was asserted by the test suite but never implemented (404); the Visual
  Library's offline listing returned nothing. Implemented and covered.

### Verified at this version

- `pytest tests -q` → 100 passed, 1 skipped (the skip needs a Blender binary).
- Frontend `tsc --noEmit` clean; production build succeeds.
- A 70.29 s, 1280×720, H.264 + AAC, 24 fps film rendered end-to-end from an automation run and
  passed all twelve FFprobe validation checks (mean volume −19.7 dB, 0.1 s timing drift).

### Known limitations at this version

- Blender renders, Piper narration and YouTube upload have never run in this environment (no binary,
  model or OAuth client). See `docs/FEATURE_STATUS.md`.
- No authentication; the app is a single-operator studio. Exposing it publicly relies on the tunnel
  boundary described in `docs/DEPLOYMENT_PLAN.md`.
- The built-in script writer is deterministic and deliberately factual — it never invents dates,
  names or numbers, which makes it honest but formulaic.
- 1080p renders work but are slow on 8 GB / integrated graphics; 720p is the default.

[Unreleased]: https://github.com/dikshantbadole0408/docuflow-ai/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/dikshantbadole0408/docuflow-ai/releases/tag/v1.0.0
