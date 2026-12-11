# Cinema Foundry v2

Autonomous production pipeline and deterministic WebGL2 / Three.js `r187` runtime for single-file HTML films (with offline MP4 export), built around:

- **Vendored ESM `three@0.187.0` + `esbuild` tree-shaking** — zero runtime network requests, zero unused bytes for pure 2D / GLSL / SVG films.
- **PBR lighting & 5 calibrated per-shot post-processing presets** — `filmic-optical`, `depth-optic`, `ink-plate`, `print-riso`, and `stark-flash`, terminating through `THREE.AgXToneMapping` + `OutputPass` with deterministic hash film grain (plus optional MIT `spite/codevember-2026` forward PBR/GI pipeline adapter).
- **Audio-first Editing Room (`edit.json` EDL)** — pure deterministic scene/camera/overlay channels addressed by `localT` and per-cut `params`, paired with `cf-audio-grid` beat/onset/RMS detection, AssemblyAI word timestamps verified on complete raw takes *before* slicing, and MP3 lead-in padding trim.
- **Upgraded split/detached `cf-verify` v3 & `cf-export-mp4`** — duration-badged every-shot contact sheet (head + midpoint), `t_cut - 1f | t_cut + 0f` cut-boundary pairs, `hold: true`-exempt motion strip, `320×180` thumbnail legibility strip, waveform + onset + word + cut timeline strip, out-of-order `seek(t)` determinism probe, same-view `before | after` revision diffs, and offline `720p` preview / `1080p` master H.264 MP4 export.
- **Extensible Technique & Primitive Catalog (`catalog/`)** — 30-verb mechanism index + curated deep multi-approach cards governed by a two-tier license gate (`code-reusable` permissive vs. `concept-only` clean-room notes) and the **Reprojection Rule** (adapt mechanisms into larger worlds; never drop standalone showcase gadgets in a void).
- **On-demand lightweight CC0 assets (`cf-cc0-fetch`)** — allowlisted Poly Haven / ambientCG fetcher with compact WebP texture transcoding and `5 MB` soft / `15 MB` hard HTML size caps.
- **Pace-layer authority (`functions/`)** — isolated protected `cinema-foundry-promotion` (consistent `max_gate_rounds`, mechanical-vs-creative round split, unmotivated-asset rejection, `Site/` publish + `expected_revision` `films.json` merge), `cf-stage-ops`, `cf-vo`, and `cf-evaluator`.

## Repository layout

- `runtime/lib/` — Tree-shaken Three.js `r187` runtime modules (`cf-three.mjs`, `cf-studios.mjs`, `cf-materials.mjs`, `cf-post-presets.mjs`, `cf-spite-bridge.mjs`).
- `runtime/scaffold/` — Starter film scaffold (`film.json`, `src/shell.html`, `src/style.css`, `src/00_util.js`–`src/90_player.js`, `src/edit.json`, `src/audio_grid.json`).
- `runtime/tools/` — CLI executables symlinked into `/usr/local/bin` inside `Cinema Foundry · runtime v4`.
- `runtime/scripts/` — Reproducible pinned-SHA MIT reference fetch and image upgrade scripts.
- `catalog/` — License-gated technique & primitive index (`index.md`), intake rules (`README.md`), and curated reprojection cards (`cards/*.md`).
- `functions/` — Self-contained Zo Cloud Function handlers (`promotion`, `stage_ops`, `vo`, `evaluator`).
- `docs/` — Skill/rubric templates and single-page system overview (`architecture.html`).
- `tests/` — Unit tests for promotion gating, mechanical vs. creative rounds, and Cinema Foundry lints.

## Public-repository hygiene

This repository holds **only** studio code, documentation, skill templates, curated catalog cards, and reproducible build scripts. Secrets, tokens, signed URLs, private workspace transcripts, protected `Holdouts/` evaluation briefs, binary captures/media from upstream repos, non-MIT assets, and code/assets from `concept-only` repositories are intentionally excluded.

See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for upstream MIT, SIL OFL, and clean-room reference notices.
