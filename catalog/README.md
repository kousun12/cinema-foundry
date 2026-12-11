# Technique & Primitive Catalog (Reprojection Library)

This catalog distills the **underlying physical, geometric, optical, and architectural mechanisms** of strong real-time creative-coding work so Cinema Foundry films can pull concrete craft ideas *on demand* and **reproject them into larger worlds and dramatic cuts**.

## The Reprojection Rule

Never copy a showcase sketch into the center of an empty void and call it a film. Whenever a Stage 2 Bible pulls a catalog entry (completely optional—`0–2` typical, or brief cut layers in a montage), it must record a **reprojection contract**:

1. **`catalog_id`** — ID from [`index.md`](index.md).
2. **Dramatic or visual job** — what tension, transition, reveal, surface decay, or structural rhyme this mechanism solves.
3. **Transformation** — how it is scaled, reskinned, constrained, hidden inside architecture/props, or keyed to `audio_grid.json` so it *no longer reads as its demo noun*.

At Stage 5, the Builder reads *only* the card(s) named in the locked Bible (plus, for `code-reusable` MIT entries only, the stripped code mirror under `/opt/cinema-foundry/refs/`), strips away kiosk/demo UI scaffolding, ensures pure deterministic `seek(t)`, wires `control_knobs` through `edit.json`'s per-cut `params`, and logs attribution when MIT code is adapted. At Stages 6a–6b, the Story Critic penalizes unreprojected "tech demo on a pedestal" usage under `originality_and_taste`.

## Two-Tier License Gate

Because `kousun12/cinema-foundry` is **public** and films should remain clean of restriction taint:

| Tier | Eligible licenses | Allowed storage & reuse |
|---|---|---|
| `code-reusable` | `MIT`, `Apache-2.0`, `BSD-2/3-Clause`, `ISC`, `CC0-1.0` | May live in the stripped code-only runtime mirror (`/opt/cinema-foundry/refs/`, excluding media, screenshots, audio, models, HDRIs, and non-permissive sub-assets). Code may be directly inspected and adapted into film modules with notice retained in `THIRD_PARTY_NOTICES.md` and film metadata. |
| `concept-only` | Noncommercial (e.g. PolyForm NC), copyleft, or unlicensed / all rights reserved | **Never** mirrored or copied (zero source lines, GLSL, models, scans, audio, or screenshots). Catalog cards describe only high-level, non-copyrightable mathematical, physical, or architectural ideas with a link upstream. |

## Adding a new source repo or paper

1. Inspect the repository's license file *and* per-folder third-party asset notes (record explicit exclusions such as personal scans or CC BY-NC audio).
2. Assign `code-reusable` or `concept-only` and record its pinned commit SHA in `THIRD_PARTY_NOTICES.md`.
3. If `code-reusable`, add it to `runtime/scripts/fetch-refs.sh` with binary/media directories excluded.
4. Add or enrich entries in [`index.md`](index.md) (keep it one compact line per mechanism, preserving contrasting interpretations when multiple authors solved the same verb differently).
5. Write a `cards/<id>.md` (`~150–250` words) with all seven fields: `id`, `license_tier` + `source_ref`, `essence`, `control_knobs`, `reprojection_examples`, `determinism_notes`, and `cost_budget`.
