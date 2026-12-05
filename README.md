![DocuFlow AI — from topic to documentary, automatically](assets/branding/banner.svg)

# DocuFlow AI

**From a topic to a finished documentary, on one ordinary machine.**

DocuFlow AI runs the whole production line: research and fact gathering → script → scene plan →
narration → visuals → subtitles → music → FFmpeg render → thumbnail → publishing metadata. It is
local-first: no GPU, no API key and no paid service is required for the core pipeline.

![Illustrative UI Preview — Not a Live Application Screenshot](assets/preview/ui-preview.svg)

*Illustrative UI Preview — Not a Live Application Screenshot. This is a design mock-up of the project
workspace, not a capture of the running application.*

## Status

> **Source publication in progress.** The full tree — FastAPI backend, React front end, the 21-table
> SQLite schema, 98 documented API operations, architecture diagrams, schema/API references, the test
> report and ten real screenshots — is being pushed from the development workspace where it was built
> and verified. Until it lands, this repository carries the project overview, the design preview above
> and the licence. Nothing here claims the source is available yet.

## What the project does

| Stage | Output |
| --- | --- |
| Research | Scoped topic brief with sources and a stated confidence |
| Script | Narration script plus a scene-by-scene shot list |
| Production | Narration, visual cards, subtitles, music bed |
| Render | H.264 + AAC film at 1280×720, 24 fps, via FFmpeg |
| Delivery | Thumbnail, title, description and tags |

## Verified, not asserted

These are the checks that were actually executed on the development machine:

- **100 backend tests pass** (1 skipped) — `pytest tests -q`.
- Films have been **produced end to end**, not merely test frames: 1280×720, H.264 + AAC, 24 fps.
- The data layer is **documented from the live database**: 21 tables, 8 indexes and 14 additive
  migrations; the API reference is generated from FastAPI's own OpenAPI schema rather than written by
  hand.
- Anything implemented but **not executed** in that environment — Blender 3D rendering, Piper
  narration, YouTube upload — is labelled that way in the documentation instead of being presented as
  working.

## Stack

`Python` · `FastAPI` · `Pydantic` · `SQLite (WAL)` · `FFmpeg` · `React 18` · `TypeScript` · `Vite` ·
`Tailwind CSS` · `pytest`

## Licence

MIT — see [LICENSE](LICENSE).
