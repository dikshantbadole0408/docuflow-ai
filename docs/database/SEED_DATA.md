# Seed data

A fresh installation seeds itself in two steps: `init_db()` writes the rows the application needs in
order to start, and `scripts/seed_demo.py` creates one example project through the public API.

The repository contains **no** sample documentary projects. `storage/` is git-ignored: renders,
images, audio and the database belong to the machine that produced them, not to GitHub.

## 1. What `init_db()` seeds automatically

Runs once per backend start, and only fills gaps — it never overwrites a value you changed.

| Rows | Table | Detail |
|---|---|---|
| 1 | `users` | `Local Producer` — the single operator account. There is no login; this row exists so foreign keys and future multi-user work have a stable owner. |
| 32 | `application_settings` | Every key in `DEFAULT_SETTINGS` (`backend/app/core/config.py`): theme, default language, per-language voice, resolution, aspect ratio, narration style, TTS provider, music volume, subtitle burn-in/font size/highlight/position, render preset/CRF/fps, scene effects, multi-shot and auto-graphics toggles, retention hours, YouTube/LLM provider settings. |

It also reconciles state rather than seeding new content: a project marked `failed` that already has
a finished export is corrected to `rendered`, so a later failed retry cannot disguise a delivered film.

Verify:

```bash
sqlite3 storage/docuflow.db "SELECT COUNT(*) FROM application_settings;"   # 32
sqlite3 storage/docuflow.db "SELECT key, value FROM application_settings WHERE key='default_language';"
```

## 2. The example project

```bash
# backend must be running: cd backend && python -m uvicorn main:app --port 8000
python scripts/seed_demo.py                       # default sample, English, 5 minutes
python scripts/seed_demo.py --language hi          # same project in Hindi
python scripts/seed_demo.py --api http://127.0.0.1:8010 --no-generate
```

It uses only documented endpoints (`POST /api/projects`, `/api/research/generate`,
`/api/scripts/generate`, `/api/scenes/generate`), so it exercises the same code path as clicking
through the studio. It does not touch SQLite directly and needs no FFmpeg, Blender, TTS or API key.

The sample is *The History of Ancient Indian Architecture* — ancient Indian temple architecture, five
minutes, English, `Deep documentary` tone, 720p, 16:9.

Output from a real run against this build:

```
  + created project #10: The History of Ancient Indian Architecture
  + research: 30 notes, 3 sources
  + script: 695 words, 293 s estimated narration
  + scenes: 12 planned, 294 s total
```

Running it twice reuses the existing project instead of creating a duplicate. Nothing is rendered:
narration, visuals and the MP4 stay manual steps, exactly as in the UI.

## 3. Resetting to a clean state

```bash
# stop the backend first
mv storage storage.old-$(date +%Y%m%d)   # keeps the old renders for comparison
mkdir -p storage                          # init_db() recreates the schema and settings
# restart the backend; then optionally: python scripts/seed_demo.py
```

Deleting only `storage/docuflow.db` also works — the schema, settings and the empty project list come
back on the next start — but any media under `storage/projects/` becomes orphaned, so move the whole
directory instead.

## 4. Data behind the screenshots

The captures in [`assets/screenshots/`](../../assets/screenshots/) come from this database after nine
documentaries had been produced on it: nine projects, 14 exports, 37 m 59 s of finished video, nine
`render_jobs` rows and the research/script/scene/subtitle rows for each film. Every number shown in
those screenshots is read from these tables by `GET /api/dashboard` — none of it is hard-coded in the
UI, and none of it is included in the repository.
