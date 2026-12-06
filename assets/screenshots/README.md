# Screenshots

**These are real captures, not mockups.** Each image was taken from this build running on
`uvicorn` (production mode: the built React bundle and the API served from one port), after nine
documentaries had been produced on the same database. If an element is missing from a capture, it is
missing from the application.

- Viewport: 1440 × 900, dark theme, then converted to WebP (quality 82) to keep the repository small.
- Project in view: **#3, *The Lost City of Mohenjo Daro*** — English, 5 minutes, status `rendered`.
- Every number on screen comes from `GET /api/dashboard` and the project endpoints; nothing is
  hard-coded in the UI.

| File | Screen | What it demonstrates |
|---|---|---|
| `01-dashboard.webp` | Studio dashboard | Totals read from the database: 9 projects, 9 completed, 37 m 59 s of finished video, 798 MB of storage; the active project's 10/10 stage checklist |
| `02-new-documentary.webp` | New Documentary | The real creation form — topic, language (English/Hindi), target duration, tone, style, resolution |
| `03-research-studio.webp` | Research Studio | Notes and sources gathered from live Wikipedia sources for the selected topic, each with a confidence label |
| `04-script-editor.webp` | Script Editor | A generated 12-scene, 771-word script with a 5 m 26 s narration budget, plus rewrite controls and TXT/DOCX export |
| `05-scene-planner.webp` | Scene Planner | The timed timeline: per-scene narration, visual prompt, duration, transition, Ken Burns direction |
| `06-blender-animation.webp` | Blender Animation | 3D controls **and** the honest capability banner: Blender is not installed on this machine, and the page says so with the exact fix instead of failing silently |
| `07-voice-studio.webp` | Voiceover Studio | Narration controls, provider state and per-scene audio |
| `08-subtitles.webp` | Subtitle Studio | 73 real cues timed from the measured narration audio, SRT/VTT export, Devanagari-capable font selection |
| `09-automatic-production.webp` | Automatic Production | The one-button pipeline with its stage list and run state |
| `10-export-publishing.webp` | Export & Publishing | SEO metadata prefilled from the SEO studio, upload guards, and the "API not configured" state that is shown instead of a fake connected channel |

Two of these captures deliberately show a limitation rather than a success — that is the point of
including them. `docs/FEATURE_STATUS.md` tracks the same features in text.

## Diagrams

There are no bitmap diagrams in `assets/diagrams/`. The architecture, data-model and workflow
diagrams are Mermaid sources that GitHub renders natively, so they cannot fall out of date with the
code that generates them:

- `docs/ARCHITECTURE.md` — system context, module map, data model, production flow, render pipeline,
  job states, deployment shapes
- `docs/database/ER_DIAGRAM.md` — all 21 foreign-key relationships, generated from SQLite
- `README.md` §4 — the 16-step production workflow
