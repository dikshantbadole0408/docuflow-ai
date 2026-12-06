# Contributing to DocuFlow AI

Thanks for looking. This document is deliberately short and concrete: it describes how the project
is actually built and checked here, not an aspirational process.

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md). For security problems use
[SECURITY.md](SECURITY.md), never a public issue.

## 1. What kind of help is useful

Welcome:

- Bug fixes with a reproduction (the bug report form asks for exactly what is needed).
- Render-pipeline fixes with the FFmpeg log that shows the failure.
- Documentation corrections — especially Windows setup steps that did not work for you.
- Support for a provider that degrades gracefully when its binary, model or key is absent.
- Tests for a behaviour that currently has none.

Not accepted:

- Features that require a paid API in the core pipeline. Optional paid providers behind a setting
  are fine *if* the default path stays free and offline-capable.
- Reformatting the whole tree, renaming modules, or "modernising" the stack in a drive-by PR.
- Claims of support that were not executed. `docs/FEATURE_STATUS.md` uses four statuses and
  upgrades nothing on the strength of "the code looks right".
- Committed media, model files, `.env` files, tokens or generated exports.

## 2. Development environment

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt

cd frontend && npm ci && cd ..
```

FFmpeg and FFprobe must be on `PATH` for the video tests:

```bash
ffmpeg -version   # must print a version
```

Optional and never required for the test suite: Blender 3.6+ (`BLENDER_PATH`), Piper
(`PIPER_PATH` + `.onnx` models), eSpeak NG, a Google OAuth client for YouTube.

Run the app the way the README describes (`docs/WINDOWS_SETUP.md` for Windows).

## 3. Layout you will be touching

| Path | Purpose |
|---|---|
| `backend/app/api/` | one router per feature; request/response contracts live here |
| `backend/app/core/` | config, SQLite schema and migrations, security helpers, file URLs |
| `backend/app/ai_engine/`, `research_engine/`, `voice_engine/`, `video_engine/` | the pipeline stages |
| `backend/app/services/` | jobs, scenes, subtitles, music, visuals, thumbnails, SEO, Blender |
| `frontend/src/pages/` | one screen per module; data comes from `src/lib/api.ts` |
| `tests/` | pytest suite, including contract tests for timing and subtitles |
| `docs/` | audit, feature status, deployment plan, setup and test reports |

New endpoints belong in an existing router unless the feature is genuinely new. New SQL goes
through `core/db.py` with an idempotent migration — never edit the schema in place on a database
that already exists.

## 4. Branches and commits

- Branch from `main`: `feat/<topic>`, `fix/<topic>`, `docs/<topic>`, `ci/<topic>`, `chore/<topic>`.
- Commit messages follow Conventional Commits, imperative mood, ≤ 72 characters for the subject:

  ```
  fix(render): keep narration aligned when a scene is re-timed
  docs(setup): correct the Piper model path on Windows
  test(subtitles): cover Devanagari cue ordering
  ```

- One logical change per commit. Do not mix a refactor with a behaviour change.
- Never rewrite pushed history, never force-push `main`, never commit secrets.

## 5. Before you open a pull request

Run the checks that cover your change, and write the actual result in the PR template:

```bash
make install            # .venv with backend + test requirements, then npm ci
make test               # sets PYTHONPATH for you; FFmpeg must be on PATH
make build              # tsc --noEmit && vite build
```

The test runner is declared in `backend/requirements-dev.txt` rather than installed by hand,
and FFmpeg/FFprobe must be on `PATH` (without them every render test fails with
`FFmpeg/FFprobe not found`). `scripts/install_ffmpeg_linux.sh` installs a static build into
`~/bin` without root.

If your change touches rendering, also render one short film and say which file you inspected
(duration, resolution, codec):

```bash
python scripts/smoke_test.py --minutes 1 --language en --wait 900
```

Rules the reviewer will apply:

- The existing features must still work; do not disable or skip a test to pass.
- A test that asserts on synthetic output is not evidence that the pipeline works — say what you
  actually ran, and what you could not run (Blender, Piper, YouTube, Docker are commonly blocked
  in CI-like environments).
- Documentation is part of the change when behaviour or setup changes.

## 6. Review and merge

Small, well-tested changes are merged quickly. Larger changes should start as an issue so the
approach can be agreed before the code exists. `main` is expected to stay green; CI runs the
backend suite on Python 3.11 and 3.12 plus a frontend typecheck and production build.

## 7. Licensing of contributions

The project is MIT licensed. By submitting a pull request you agree that your contribution is
provided under the same MIT terms (inbound = outbound). Do not paste code you cannot license this
way; note the source and licence of any adapted snippet in the PR.
