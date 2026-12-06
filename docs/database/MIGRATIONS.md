# Migrations

There is no Alembic or Django-style migration folder, and that is deliberate: the application ships
to a laptop, not to a fleet, so the schema is created and extended in place by two functions in
`backend/app/core/db.py`.

| Function | When it runs | What it does |
|---|---|---|
| `init_db()` | Once per backend start (FastAPI lifespan) | `executescript(SCHEMA)` — 21 `CREATE TABLE IF NOT EXISTS` statements and 8 `CREATE INDEX IF NOT EXISTS` statements — then calls `migrate()`, seeds settings and reconciles stale project statuses |
| `migrate()` | Called by `init_db()` | Adds any column listed in the `MIGRATIONS` table that the existing database does not already have |

Because every statement is idempotent, starting the backend twice — or starting it against an
existing database from an older build — is safe. `init_db()` logs `Database ready at ...`; when
columns were added it also logs `Schema migrated: scenes.voice_speed, ...`.

## The 14 additive migrations

`MIGRATIONS` is a list of `(table, column, ddl)` tuples. Each entry is applied only if the column is
missing:

| Table | Column | Definition |
|---|---|---|
| `scenes` | `voice_speed` | `REAL` |
| `scenes` | `voice_base_path` | `TEXT` |
| `scenes` | `graphics` | `TEXT NOT NULL DEFAULT '{}'` |
| `scenes` | `effects` | `TEXT NOT NULL DEFAULT '[]'` |
| `scenes` | `shot_count` | `INTEGER NOT NULL DEFAULT 0` |
| `scenes` | `render_engine` | `TEXT NOT NULL DEFAULT 'ffmpeg'` |
| `scenes` | `blender_clip_path` | `TEXT` |
| `scenes` | `blender_options` | `TEXT NOT NULL DEFAULT '{}'` |
| `media_assets` | `meta_json` | `TEXT NOT NULL DEFAULT '{}'` |
| `render_jobs` | `validation` | `TEXT` |
| `render_jobs` | `scene_states` | `TEXT` |
| `render_jobs` | `options_json` | `TEXT` |
| `exports` | `validation` | `TEXT` |
| `projects` | `production_mode` | `TEXT NOT NULL DEFAULT 'manual'` |

These exist because features were added after the first database had already been created on a real
machine; a user updating the code must not lose their projects.

## Changing the schema

**Adding a nullable column or one with a default** (the common case):

1. Append a tuple to `MIGRATIONS` in `backend/app/core/db.py`.
2. If the column should also exist for brand-new databases, add it to the matching `CREATE TABLE`
   in `SCHEMA` as well, so a fresh install and a migrated install end up identical.
3. Restart the backend, then confirm both paths: `make docs` regenerates
   [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) from the live database, and the diff should show the new
   column exactly once.
4. `PYTHONPATH=backend .venv/bin/python -m pytest tests -q` — the suite always starts from a fresh
   temporary database, so it exercises the `SCHEMA` path, not the migration path.

**Adding a table**: add the `CREATE TABLE IF NOT EXISTS` and any indexes to `SCHEMA` with the other
tables; `executescript` picks it up on the next start. Add a one-line purpose to the `PURPOSE` map in
`scripts/generate_docs.py`, otherwise the generated schema page lists it under *Undocumented tables*
(that check is intentional).

**Renaming or dropping a column**: not supported by the additive helper, because SQLite cannot drop a
column before 3.35 and a rename silently breaks older code. The safe procedure is
[back up](#backup-and-restore), write the new column, backfill it with an `UPDATE`, and switch the
code over in the same change.

## Backup and restore

The database is a single file, and WAL mode keeps the main file consistent, so a copy is a valid
backup **only when the backend is stopped** — or when you ask SQLite to do it:

```bash
# Consistent hot backup, backend can keep running
sqlite3 storage/docuflow.db ".backup 'storage/docuflow.db.bak-$(date +%Y%m%d)'"

# Or, equivalently, from Python (no external binary needed)
.venv/bin/python -c "import sqlite3; \
  s=sqlite3.connect('storage/docuflow.db'); d=sqlite3.connect('storage/docuflow.db.bak'); \
  s.backup(d); d.close(); s.close()"
```

Restore by stopping the backend, moving the current file aside, and putting the backup in its place.
The `storage/projects/` tree is not inside the database: copy it too, or the restored rows will point
at media that is no longer there.

Verify a backup before trusting it:

```bash
sqlite3 storage/docuflow.db.bak "PRAGMA integrity_check; SELECT COUNT(*) FROM projects;"
```

`PRAGMA integrity_check` must print `ok`. A file that fails it is not a backup.

## Integrity guarantees the code relies on

- `PRAGMA foreign_keys=ON` on every connection (`db.connect()`), so `ON DELETE CASCADE` really runs —
  deleting a project removes its scenes, scripts, research, exports and jobs.
- `PRAGMA journal_mode=WAL` and `synchronous=NORMAL`: durable across process crashes, and one writer
  never blocks readers (the UI polls progress while a render runs).
- One connection per operation, never shared across threads — see the module docstring in `db.py`.
