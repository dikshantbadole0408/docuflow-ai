# DocuFlow AI — feature status

Maintained checklist of what is implemented, what was tested, and what is intentionally deferred.
"Tested" means it was exercised against the running backend during development, not just written.

## Completed and verified

### Foundation
- [x] FastAPI backend, SQLite schema (18 tables, foreign keys, WAL), structured logging
- [x] React + TypeScript + Vite + Tailwind frontend, 14 screens, dark studio theme
- [x] Health, settings, environment diagnostics, storage reporting
- [x] Background render jobs with real FFmpeg progress and per-job logs

### Module 1 — Dashboard
- [x] 6 stat widgets, production chart, pipeline status per stage, recent projects/exports/activity
- [x] Storage breakdown per folder, disk free, quick create

### Module 2 — Project creator
- [x] 3-step wizard: topic/title/category/audience, language/duration/tone/complexity/style,
      aspect ratio, resolution, narration voice
- [x] "Create only" and "Create & research" paths

### Module 3 — Research
- [x] Wikipedia search + extracts, stored with real URLs, publisher and licence note
- [x] Dated facts, year-ordered timeline, verification checklist
- [x] Planning prompts explicitly labelled as guidance (never presented as verified fact)
- [x] Offline behaviour: planning notes, no invented references

### Module 4 — Script
- [x] Duration-budgeted English and Hindi generation, scene markers, sources footer
- [x] Manual editing with `user-edited` marking, rewrite/expand/shorten per scene
- [x] TXT and DOCX export (DOCX written without extra dependencies)
- [x] Optional LLM provider (Ollama / OpenAI-compatible) with validation + template fallback

### Module 5 — Scene planner
- [x] Script → scenes, editable title/narration/duration/transition/music mood
- [x] Add, delete, reorder, per-scene rewrite, per-scene narration button
- [x] Timeline reindexing (start/end times) after every change

### Module 6 — Voice studio
- [x] Edge TTS provider with tested male voices (English and Hindi)
- [x] eSpeak NG and silent fallbacks; provider capability reported honestly
- [x] Speed/volume control, preview generation, per-scene regenerate, merged narration export
- [x] Measured audio duration drives scene duration

### Module 7 — Visual library
- [x] Wikimedia Commons search with licence and credit stored per asset
- [x] Locally generated cinematic title art (always available, no rights issues)
- [x] Per-scene upload, replace, asset register with attribution

### Module 8 — Video editor / renderer
- [x] Ken Burns `zoompan`, `xfade` crossfades, `acrossfade` audio, dip-to-black transitions
- [x] Intro and outro cards, watermark, burned subtitles, loudness normalisation
- [x] Music bed mixing at low volume, `alimiter`, faststart MP4
- [x] 480p/720p/1080p and 16:9 / 9:16 / 1:1, real progress, export history, download
- [x] Verified output: 1280×720, H.264 + AAC 48 kHz, ~76 s, mean volume -20 dB

### Module 9 — Subtitles
- [x] Cue timing from real narration duration, SRT + VTT export
- [x] Editable SRT with re-parse, font family/size/highlight, ASS burn-in with Devanagari font
- [x] Hindi rendering visually verified in the rendered MP4

### Module 10 — Music and sound design
- [x] Six synthesized moods (dramatic, historical, mystery, educational, emotional, ambient)
- [x] Cached beds, per-project mood assignment, user track import, volume control
- [x] Royalty-free by construction; narration stays dominant in the mix

### Module 11 — Thumbnail studio
- [x] 1280×720 JPG + PNG, headline/subtext, colour, position, font size
- [x] Background from scene image or user upload, version history

### Module 12 — SEO studio
- [x] Title, description with chapters, tags, hashtags, keywords, thumbnail text, pinned comment
- [x] Fully editable, copy buttons, chapter timestamps

### Module 13 — YouTube
- [x] OAuth 2.0 flow with state validation, channel lookup, encrypted token storage
- [x] Resumable upload with progress, privacy, category, tags, title, description, thumbnail attempt
- [x] Explicit approval gate, quota explanation, clear setup guidance
- [ ] Live upload not tested — requires a real Google Cloud OAuth client

### Module 14 — Project history
- [x] Search and status filter, open, duplicate, delete (with files), JSON export

### Module 15 — Settings
- [x] Environment diagnostics (FFmpeg, fonts, TTS, LLM, YouTube), project defaults
- [x] Provider configuration, music level, temp retention, pipeline toggles
- [x] Storage usage and safe cleanup (temp / orphans; never final exports or active projects)

## Deferred / not implemented

- AI-generated photographic imagery or AI video generation (paid or GPU-heavy)
- Whisper-based subtitle alignment (timing already comes from measured audio, so it is unnecessary)
- Animated maps, infographics, motion graphics templates
- Multi-voice casting and additional Indian languages
- Automatic Shorts extraction, scheduled publishing, multi-channel management
- Cloud/GPU rendering, collaboration, templates marketplace

These are deliberate: the MVP prioritises a genuinely working five-minute documentary over breadth.
