# DocuFlow AI — User Guide

A walkthrough of the real workflow, in the order the studio expects it.
Every stage saves to the local database, so you can close the app and come back.

---

## 0. The shape of the app

Left sidebar, four groups:

| Group | Pages |
|---|---|
| Plan | Dashboard, New Documentary, Research, History |
| Write | Script Editor, Scene Planner |
| Produce | Blender Animation, Voice Studio, Visual Library, Timeline Editor, Subtitles, Music |
| Publish | Thumbnail, YouTube SEO, Export & Publishing, Settings |

The header shows the selected project and a stepper built from that project's **real**
status (`draft → researched → scripted → scenes_ready → narrated → visuals_ready →
subtitled → rendered → published`). If a stage has not happened, it is not lit.

## 1. Create a documentary

**New Documentary** → topic, language (English/Hindi), duration (1–10 min), category,
tone, narration style, resolution (720p recommended), aspect ratio.

Duration drives the script budget: ~142 spoken words per minute in English, ~128 in Hindi.
A 5-minute film therefore gets roughly 700 words, split across 6–12 scenes.

## 2. Research

**Research → Run research.** DocuFlow queries Wikipedia's REST API and Wikimedia Commons
and stores each finding as a note **with its source URL and retrieval date**.

- Anything the app did not find in a source is labelled *planning guidance*, never a fact.
- There is no fact-checking service behind this. The "verification" column says where a
  claim came from (stored source vs. generated guidance); it does not certify truth.
- **Export** writes a Markdown research report with every URL.

You can skip research; the script will then be thinner and explicitly generic.

## 3. Script

**Script Editor → Generate script.** You get an outline, sections, and scene-by-scene
narration. Edit any text: edited text is marked `user-edited` and regeneration will not
silently overwrite it.

**Export** saves `.md`/`.txt`. **Save** persists to the database immediately.

The built-in writer is deterministic and fact-conservative. For richer prose, connect a
local LLM in `.env` (`DOCUFLOW_LLM_PROVIDER=ollama`).

## 4. Scenes

**Scene Planner → Generate scenes.** Each scene gets a number, duration, the narration it
carries, a visual description, a camera movement and an animation instruction.

- Edit, add, delete, reorder, or ask for a single scene rewrite.
- Durations become real durations after narration exists (measured audio beats estimates).
- **Preview** shows the scene card as the renderer will frame it.

## 5. Narration

**Voice Studio → pick a voice → Generate narration.**

- Edge TTS voices work online with no key (`en-US-GuyNeural`, `en-GB-RyanNeural`,
  `hi-IN-MadhurNeural`, …).
- Piper voices appear **only** if the model files exist on disk (see `WINDOWS_SETUP.md` §5).
- Per-scene: **Preview** (short sample), **Generate**, **Regenerate**, **Delete**, and a
  speed control. The measured duration is written back to the scene.
- Pacing panel compares planned vs. actual and offers a one-click speed sync.

If a provider is unavailable the app says exactly which binary or model is missing; it never
plays silence and calls it success.

## 6. Visuals

**Visual Library → Assign visuals.** Provider order: Wikimedia Commons (keyless) →
Openverse → Pexels/Pixabay (if keys are set) → locally generated title art.

- Each asset records its source, licence and credit.
- **Shots** gives each scene 1–3 stills for Ken Burns motion; **Look** sets the grade.
- Upload your own image or video per scene (size/type validated).
- The library lists only files that still exist on disk.

## 7. 3D animation (optional)

**Blender Animation.** The banner tells you the truth: version detected, or "not found —
2D motion graphics will be used".

Per scene: choose style/environment, camera move, lighting, then **Render scene**. Progress
is Blender's own percentage; the finished clip path is shown when it lands. **Remove clip**
returns the scene to 2D. **Render all scenes** queues the project.

A failed 3D render falls back to 2D for that scene and shows the log — the film still renders.

## 8. Subtitles

**Subtitles → Generate.** Cues come from the measured narration timing, so they match the
audio rather than a guess. Hindi Devanagari survives the round trip (verified). Edit text or
timestamps, then **Export SRT** / **VTT**. Burn-in uses an ASS file that accounts for the
intro card offset.

Not generated: word-level karaoke highlighting.

## 9. Music

**Music → choose mood → Generate.** Beds are synthesised locally with FFmpeg (so they are
royalty-free by construction). Volume is mixed low under the voice (`music_volume`, default
0.10). Remove or replace per project.

## 10. Render

**Export & Publishing → Preflight → Render.**

Preflight tells you what is missing (no narration, no visuals, no script) before spending
minutes. The render:

1. builds one clip per scene (Blender clip if present, else Ken Burns on the stills),
2. joins clips with generated dissolve clips (no `xfade` stream error),
3. places narration at absolute timeline positions, never crossfading speech,
4. mixes the music bed, applies loudness normalisation (−16 LUFS), burns subtitles if on,
5. validates the MP4 with FFprobe and stores the result with the job.

While it runs you get real FFmpeg progress, a log tail, and a cancel/retry path. When done:
the MP4 plays in the page, **Download** saves it, **Open folder** reveals it on the local
machine (loopback only).

Output: `D:\DocuFlowAI\storage\projects\project_XXXX\video\docuflow_XXXX_720p_24fps_<job>.mp4`
(1280×720, 24 fps, H.264 + AAC).

## 11. Publish

- **Thumbnail Studio** → 1280×720 JPEG + PNG from the topic and style.
- **YouTube SEO** → title, description with chapter timestamps, tags, hashtags, pinned
  comment. Edit and save; copy into YouTube by hand if you have not connected OAuth.
- **Export & Publishing → YouTube** is optional and needs your own Google Cloud OAuth
  client (`README.md` §7). Upload always requires ticking the approval box; nothing is
  ever published automatically.

## 12. One-click production

**Automation** chains research → script → scenes → voice → visuals → subtitles → music →
render → quality check → SEO → thumbnail with persistent stage records. You can cancel at
any stage. Progress is derived from the underlying job counters, not a timer.

## 13. History and settings

**History** lists every project with its real status, exports and size; duplicate or delete
(confirmation required). **Settings** persists defaults and shows the environment report:
FFmpeg/FFprobe paths, Blender version, TTS providers and installed Piper models, storage
location, database path, disk usage, temp cleanup.

## 14. What to expect (honest expectations)

- 720p 5-minute film on integrated graphics: roughly 3–8 minutes of FFmpeg time, more if
  Blender clips are involved.
- Procedural visuals are typographic title art, not photography — assign Wikimedia assets
  for archival look.
- The template writer is factual but plain; an LLM makes it read better.
- Nothing is uploaded anywhere without an explicit action.
