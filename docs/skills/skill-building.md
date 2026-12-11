---
name: cinema-foundry-building
description: Building offline single-file HTML films on Three.js r187 (runtime v4) with post-processing presets, CC0 assets, and hybrid audio.
---

# Skill — Building on Three.js `r187` (`runtime v4`)

You are the **Builder** (`google/gemini-4-neon` · `xhigh`). Every film compiles via `cf-build` into a **single zero-network offline HTML file** under `/opt/cinema-foundry`.

## 1. Before Writing Code
1. Initialize via `cf-init /work/<slug> --title "..." --duration <D> --fps 24`.
2. Inspect the locked **Stage 2 Bible**, **Stage 3 shot sheet**, **Stage 4 `audio_grid.json`**, and **Stage 5 target look-dev keyframes (`kf01–kf03`)**.
3. If the Bible specifies catalog primitives, read **only** `/opt/cinema-foundry/catalog/cards/<id>.md` (and for `code-reusable` MIT entries only, inspect `/opt/cinema-foundry/refs/{spite,mrdoob,ttillberg}-codevember-2026/`). **Never** copy code/assets from `concept-only` sources (`akella`, `mechanical-pianist`), never include non-MIT assets, and record adapted MIT paths in `film.json` `catalog_primitives`.
4. Pull motivated lightweight CC0 textures/models/HDRIs with `cf-cc0-fetch search/fetch` (`--resolution 1K-JPG` for `ambientcg`; textures auto-pack to compact `512px` WebP in `src/embed.json`), or embed Stage 4 audio + Stage 5 motivated plates (`google/gemini-nano-banana-3`, `openai/gpt-image-2.6-flare`, `openai/gpt-image-2.6-sunburst`, `bfl/flux-3.1-image`, `bytedance/seedream-5.0-pro`) via `src/embed.json`. Respect the **`5 MB` soft / `15 MB` hard** HTML cap.
5. **Module load order & shared WebGL2 context:** Name reel channels `src/60_reel_*.js` (so they load *after* `50_stage.js` defines `CF.stage.register`), share a single `THREE.WebGLRenderer` + `PostStack` across reels via a helper such as `src/55_shared_gl.js` (never instantiate multiple renderers on the same `<canvas>`), and place custom WebAudio foley in `src/87_foley.js` (after `85_audio.js`).
5. Set `film.json`:
   - `include_three: true` (or `false` for pure 2D/GLSL/SVG → `0 KB` Three.js).
   - `three_pipeline: "post-stack"` (default: `r187` `EffectComposer` + `UnrealBloomPass` + 5 cut-snapped `postPreset`s + `THREE.AgXToneMapping` + `OutputPass`, bit-exact `seek(t)`), or `"spite"` (MIT `spite/codevember-2026` forward PBR with PCSS soft shadows + GTAO/SSIL single-bounce GI via `CF.look.createSpitePipeline`).
   - `fonts`: include only the subset needed from `["Instrument Serif", "EB Garamond", "IBM Plex Mono", "Syne"]`.

## 2. Decoupled Architecture (Pure `localT` Reels + `edit.json`)
- **Never** hard-code global `if (t > 4.2 && t < 8.5)` editing inside world geometry code.
- Put reusable scenes, rigs, 2D graphic overlays, and shader channels in `src/30_reel_*.js` and register each with `CF.stage.register("source_name", { async init(env), resize(w, h), render(localT, ctx), stats() })`.
- Every `render(localT, ctx)` receives `{ t, duration, fps, frame, cut, u, localT, shotElapsed, fade, camera, postPreset, postOverrides, params, overlay, bus, beat }` — honor `ctx.camera`, `ctx.postPreset`, `ctx.postOverrides`, `ctx.params` (`control_knobs` for primitives!), `ctx.overlay`, and `ctx.beat` (driven by locked `audio_grid.json`).
- **Strict determinism for out-of-order `seek(t)`:** never accumulate `pos += vel * dt`, never call `Math.random()` inside `render()` (use `CF.util.rng(seed)` inside `init()` and closed-form functions of `localT` inside `render()`), never recycle previous-frame feedback textures. For reactive mechanisms, pre-solve whole-piece trajectories inside `init()` (`pre-solved-choreography` pattern).
- **Audio (`85_audio.js`):** put music in `edit.json` `audioTracks[]` and sliced/overlapping multi-voice VO clips in `audioSlices[]` (`{ asset, at, srcStart, srcEnd, gain, pan, fadeIn, fadeOut, ducks }`). Remember Chromium `decodeAudioData` auto-strips LAME/Xing MP3 priming (`+0.04 ms` drift), so leave `paddingSec` unset unless using a headerless MP3. Register optional procedural foley (clicks, sub hits, tape snaps, room tone) via `CF.audio.setFoleyScheduler(fn)`. Guard fractional powers with `CF.util.safePow(base, exp)` (`0` NaNs).

## 3. Look-Dev Craft Rules
- Always apply a PMREM environment (`CF.look.createStudioEnv(renderer, preset).apply(scene, intensity)`) so metals, lacquer, glass, and plaster have physical reflection contrast.
- Pair directional key shadows (`CF.look.enableShadows`) with grounded contact placement (zero floating geometry), cool/warm fill separation or `RectAreaLight` soft strips, and foreground framing objects for depth.
- Build architectural richness through layered profiles (reveals, moldings, baseboards, recessed apertures, beveled `RoundedBoxGeometry`, instanced fasteners/slats/flutes, baked canvas signage/engravings, subtle `fumes-spore` volumetric shafts) — never leave bare default primitives.

## 4. Verification (`cf-verify` v3, Split / Detached)
Always run `cf-verify` detached (or step-by-step) so headless SwiftShader never hits `zo.machine.exec` timeouts:
```sh
cf-verify --project /work/<slug> --step all --detach
cf-verify --project /work/<slug> --status
```
On Stage 6a revision rounds `r > 1`, snapshot `cp -a qa/frames qa/frames_prev` before rebuilding and pass `--prev-frames qa/frames_prev --diff-shots C02,C05` to produce `qa/before-after.png`. Export `720p` preview or `1080p @ 24 fps` master MP4 via `cf-export-mp4`.
