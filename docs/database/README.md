# Database

DocuFlow AI stores everything in **one SQLite database** at `storage/docuflow.db`. There is no
second production database: the application is a single-operator studio, and the whole point of the
design is that the files, the database and the renders live together on the machine that owns them.

| Document | What it answers |
|---|---|
| [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) | Every table, column, type, key, index and current row count |
| [ER_DIAGRAM.md](ER_DIAGRAM.md) | The 21 foreign-key relationships, as Mermaid |
| [MIGRATIONS.md](MIGRATIONS.md) | How the schema is created and extended, and how to change it safely |
| [SEED_DATA.md](SEED_DATA.md) | What is seeded on first boot and how to create an example project |

`DATABASE_SCHEMA.md` and `ER_DIAGRAM.md` are generated from the live database by
`scripts/generate_docs.py`; run `make docs` after changing a table. Nothing in them is
hand-maintained, so they cannot drift from what the code actually creates.

## Layout on disk

```
storage/
├── docuflow.db                     SQLite database (WAL: also .db-wal and .db-shm)
├── docuflow.db.bak-YYYYmmdd        Optional manual backup
├── fonts/                          Noto fonts used for burned-in subtitles (SIL OFL)
├── projects/project_000N/
│   ├── images/  audio/  video/     Per-scene media and the final MP4
│   └── ...
└── temp/                           Scratch space, cleared on request from Settings
```

Paths are stored **relative** in the database and resolved against the storage root at read time,
so a project folder can be moved or copied to another machine without rewriting rows.

## Settings that are not in the environment

Runtime preferences (default language, voice, resolution, subtitle font size, render CRF,
retention hours) live in the `application_settings` table, not in `.env`. `.env` holds only what a
process needs before the database exists: storage root, database path, port, and optional provider
credentials. `GET /api/settings/environment` reports which providers are actually configured.

## Why not PostgreSQL

The honest answer: nothing in the application requires it today. All writes come from one backend
process and a small worker pool, SQLite is in WAL mode with foreign keys enforced, and the backup is
a file copy. A hosted database would add a second source of truth for the same files and a network
hop on every timeline update.

The points where a migration would be felt are already isolated: every statement goes through
`backend/app/core/db.py`, which exposes `query_all`, `query_one`, `execute` and `execute_rowcount`
and no other module opens a connection. If multi-user hosting is ever needed, that module is where a
Postgres pool (plus a JSONB column type for the `*_json` fields) would be introduced — and the
`AUTOINCREMENT`/`?` placeholders would need rewriting to `SERIAL`/`%s`. That work has **not** been
done, and nothing in this repository claims it has.
