# Brand identity

Original artwork for DocuFlow AI. Everything here was drawn for this repository — no third-party
template, icon pack or stock asset.

| File | Use |
|---|---|
| `logo.svg` | The mark: a film frame with three timeline bars and a play head. Square, safe icon for avatars and favicons. |
| `banner.svg` | Repository banner (1280 × 320) referenced at the top of the root `README.md`. Vector, so it stays sharp on high-density displays. |
| `banner.png` | The same banner flattened to PNG for places that reject SVG — GitHub's repository *social preview* only accepts PNG/JPG. Rendered from `banner.svg` at exactly 1280 × 320. |

## Palette

| Role | Value | Where it is used |
|---|---|---|
| Background | `#0B1220` → `#080D18` | Banner, app shell |
| Surface | `#0F1A2C` / `#14203A` | Logo tile, panels |
| Primary text | `#F2F6FC` | Wordmark, headings |
| Secondary text | `#8FA3BF` | Taglines and captions |
| Muted text | `#5F7796` | Metadata lines |
| Accent | `#E3B25C` | Timeline, play head, primary buttons |
| Hairline | `#1B2A44` | Rules and connectors |

The application uses the same navy-and-amber pair (`frontend/src/index.css`), so the README banner,
the logo and the product do not look like three different projects.

## Type

The wordmark uses the reader's system UI sans (`Segoe UI`, `Helvetica Neue`, Arial) at 600 weight.
Nothing is embedded, so the SVGs stay a few kilobytes and never carry a font licence of their own.

The application's own subtitle rendering bundles **Noto Sans**, **Noto Serif Display** and
**Noto Sans Devanagari** (`storage/fonts/`), which are licensed under the SIL Open Font License 1.1 —
see §16 of the root README. Those fonts are product dependencies, not brand assets.
