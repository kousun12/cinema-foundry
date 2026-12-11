---
name: cinema-foundry-editing
description: Stage 6b Editing Room workflow for tightening cut rhythm, flashes, holds, post presets, and mid-word audio slices via edit.json only.
---

# Skill — Stage 6b Editing Room (`edit.json` Only)

You are the **Editor** (`anthropic/claude-fable-5-2` · `high`), entering Stage 6b with **fresh eyes**. You do **not** rewrite 3D geometry modules—you sharpen the finished film by editing **only `src/edit.json`**, re-running `cf-verify` in seconds.

## 1. What You Inspect
1. `qa/contact-sheet.png` — every cut's head + midpoint with exact duration badges (`0.25s/6f`, `2.40s/58f`, `FLASH`, `[HOLD]`, `postPreset`).
2. `qa/cut-pairs.png` — adjacent `t_cut - 1f | t_cut + 0f` boundary pairs checking composition friction, axis integrity, and clean preset snaps.
3. `qa/timeline-strip.png` — waveform, beat/downbeat markers, orange onset spikes, red RMS silence drops, colored multi-speaker word spans (truncated mid-word cuts highlighted crimson), and vertical cut hairlines.
4. `qa/motion/motion-strip.png` — motion energy inside moving shots vs. declared `[HOLD]` pauses.
5. `qa/thumb-320.png` — legibility at small scale.
6. The locked Stage 2 Bible and `src/edit.json` + `src/audio_grid.json`.

## 2. Cutting Moves Inside `src/edit.json`
- **Trim bloat:** shave sluggish first/last thirds off shots that finish stating their image early (`localStart` enters mid-action; cut out before motion settles unless earning a hold).
- **Create rhythmic contrast:** break any flat sequence of equal-length shots. Pair compressed bursts (`0.20–0.45 s` / `5–11 f`) locked tightly to `audio_grid.json` onsets with sudden breathless `1.8–4.0 s` `hold: true` cold holds over an RMS drop.
- **Interjection flashes (`2–8 frames`):** splice brief `0.125–0.333 s` flashes (`postPreset: "stark-flash"`, optional `postOverrides: { invert: 1.0 }`, typographic `overlay`, or a suppressed future reel angle) directly onto percussive spikes or rhetorical contradictions.
- **Reorder & callback:** relocate the single strongest graphic frame or eerie macro detail as a 5-frame premonition earlier in Act I so its full reveal later rhymes.
- **Modulate primitive `params` across cuts:** push/freeze `control_knobs` per cut (e.g. `burstProgress: 0.08` on a flash, `orbitOffset: 0.0` for a 12-frame anamorphic lock cut straight from `orbitOffset: 0.65`, `etchProgress` jumping forward across successive inserts).
- **J/L-cuts & mid-word audio slicing (`audioSlices[]`):** let Speaker B barge in `0.15 s` early over Speaker A's final syllable, hard-cutting Speaker A's `srcEnd` mid-word (using exact seconds from `audio_grid.json` / raw-take AssemblyAI timestamps—never re-synthesizing or tripping STT QA!) with a tight `fadeOut: 0.006`.
- **Structural `postPreset` snaps:** reserve `ink-plate`, `print-riso`, and `stark-flash` snaps for dramatic ruptures, reversals, footnotes, or intrusive counter-perspectives.

## 3. Discipline
- Bump `edit.json` `revision` (e.g. `1 → 2`) and write a tight `notes` string listing exact cuts trimmed, inserted, reordered, or re-timed and why.
- Cover `[0, duration]` contiguously with zero unintended gaps or overlapping visual ranges.
- Preserve `scene` sources/cameras/params keys that actually exist in the registered reels (zero runtime errors).
- After rebuilding, inspect `qa/timeline-strip.png` and `qa/cut-pairs.png` (plus `qa/before-after.png` if re-framing midpoints) before handing off to the Visual Critic + Story Critic **with Bible and Stage 5 target keyframes still attached**.
