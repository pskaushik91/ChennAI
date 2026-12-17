# ChennAI product film
> Part of **ChennAI** · map: [root CLAUDE.md](../../CLAUDE.md) · records: [docs](../../docs/CLAUDE.md) · [decisions](../../docs/architecture/decisions.md)

A motion-graphic demo of ChennAI for prospective business customers, built as a deterministic HTML
timeline and rendered to MP4: a full film (2:42) and a short cut (1:25), each with and without a
synthesized soundtrack. It is presentation material: nothing here is imported by, or changes, the
platform.

## What is in the film

| # | Scene | Says |
|---|---|---|
| 1 | The problem | One question, six systems; a generic assistant cannot reach them and guesses |
| 2 | Title | ChennAI: ask counterparty credit risk in plain English |
| 3 | The product | A real question typed, streamed, answered; the WARNING badge; provenance; the conversation's running API cost |
| 4 | How it works | Orchestrator, six specialists, one MCP gateway, Atlatica, the evaluator |
| 5 | What it covers | Real answers from each specialist, plus a follow-up that keeps context |
| 6 | Guardrails | Seven controls, then the grounding audit as the product shows it |
| 7 | Honest limits | Ambiguous names, stale data, unavailable systems, malformed responses |
| 8 | Agent Canvas | Every agent's model, prompt and tools; a real saved edit; locked safety rules; tool budget and on/off; history and revert; the marked answer |
| 9 | Built to fit | Models are configuration, not code; modular and open; read-only |
| 10 | Close | Tagline and the fictional-data notice |

## Where the content comes from

Every product screen is a **screenshot of the running app**. The captures come from several runs
on the same seeded stack, and the responses behind them are kept in `assets/responses-*.json`.
Figures and tool names in the drawn scenes are taken from those responses, except the data
fragments on the scene 1 system cards, which are seeded values from the expectations manifest
(`data/seeds/_out/manifest.json`). No screen is mocked up and no performance figure is claimed.

Two illustrations are schematic rather than captured, and are drawn as diagrams, not as product
UI: the "generic AI" guess in scene 1 and the malformed-response example in scene 6. The scene 4
diagram follows the run of "Is Northwind within its limits, and what is its NSE utilization?",
which called `credit_risk.get_nse` and `limits.get_status`.

The Agent Canvas scene shows a real edit: `capture.mjs` switches LimMon Limits to the second
selectable model, saves it, opens the history, asks one question under the edit, then resets
LimMon through the API. Each capture run therefore appends two revisions to the shared, append-only
configuration history, and leaves the configuration as it found it.

The film follows the platform's own position ([docs/CLAUDE.md](../../docs/CLAUDE.md), "Safety
boundaries"): controls are described as controls, never as guarantees; tool scoping and the demo
sign-in are not presented as security; the fictional-data notice stays on screen.

## Files

| Path | What |
|---|---|
| `capture.mjs` | Drives the running chat UI with Playwright and saves 3x screenshots, element rectangles and the raw API responses |
| `prep-assets.mjs` | Crops and scales raw captures into `assets/` and writes `assets/meta.js` |
| `src/engine.js` | The clock: every frame is a pure function of `seek(t)` (paused Web Animations + tick callbacks) |
| `src/timeline.js` | The nine scenes |
| `src/index.html`, `src/film.css` | Markup and styles, using the chat UI's own colour tokens and fonts |
| `src/scenes.js` | The scene clock: each scene's length, stated once for the timeline and for `finish.mjs` |
| `render.mjs` | Screenshots each frame at 1920×1080 into a frames directory |
| `soundtrack.mjs` | Synthesizes the music bed from sine partials: pad chords, arpeggio, pulse, a bell per scene change |
| `finish.mjs` | Encodes the frames into the full film and the short cut, scores each, and muxes the audio |
| `out/` | Rendered videos (git-ignored) |

## Deliverables (`out/`)

| File | What |
|---|---|
| `chennai-demo.mp4` | Full film with soundtrack |
| `chennai-demo-silent.mp4` | Full film, no audio |
| `chennai-demo-short.mp4` | Short cut with soundtrack |
| `chennai-demo-short-silent.mp4` | Short cut, no audio |

The short cut is an edit of the same frames: the ranges listed in `finish.mjs` (`SHORT`), joined by
0.2-second dissolves. It leaves out the knowledge-graph step, most of the answer montage, four of
the seven guardrails, half of the Agent Canvas scene and the "Built to fit" scene.

The soundtrack is generated, not licensed: every note is diatonic to D major and is cued from the
scene clock, so it follows any re-timing. It is mixed to -18 LUFS. It was checked by measurement
(loudness, peak, band balance, a spectrogram), **not by ear**. Listen before publishing, and use
the silent files if it does not suit.

## Re-rendering

Needs Node, ffmpeg, and the UI's `node_modules` (for Playwright). Fonts load from Google Fonts, as
they do in the app; the renderer fails rather than fall back to a system font.

```bash
node scripts/demo-video/render.mjs --out /tmp/chennai-frames
```

```bash
node scripts/demo-video/finish.mjs --frames /tmp/chennai-frames
```

Open `src/index.html` in a browser for a real-time preview with a scrubber (space, ←, →).

To refresh the screens, start the stack (`make dev-up`), then capture and prepare. Answers are
written by a live model, so they differ run to run; check the new captures before rendering.

```bash
node scripts/demo-video/capture.mjs /tmp/chennai-capture
node scripts/demo-video/prep-assets.mjs /tmp/chennai-capture /tmp/chennai-capture
```

The film asks about "Northwind" because, when it was captured, a display name without its `(demo)`
suffix did not resolve. That was fixed afterwards (decision **P79**), so a recapture can use full
display names such as "Golden State Securities".
