# `shatter` — Suspended Fracture & Layered Crack Webs

- **id:** `shatter`
- **license_tier:** `code-reusable` (MIT; `akella` concept-only)
- **source_ref:**
  - `spite-codevember-2026/2/` — high-speed-photograph suspended burst fragments pushed radially from an impact origin (WebGL2 `r187`, MIT).
  - `mrdoob-codevember-2026/02/` — refractive crystal/glass solids fracturing into sharp tumbling shards (MIT).
  - `ttillberg-codevember-2026/02/` — eight parallel painted glass panes pierced sequentially, each generating radial + concentric crack webs and ejecting detached polygons along the trajectory (MIT).
- **essence:** Pre-partition a planar or volumetric shell via radial/Voronoi polygons (seeded deterministically around an impact point `(ix, iy)`), then animate per-shard ballistic displacement `(pos = p0 + v * t_s + 0.5 * g * t_s^2)` and angular spin with near-zero time dilation (`bullet-time` hold right after impact) plus hairline refractive crack edges.
- **control_knobs:** `impactTime`, `burstProgress` (`0 = hairline crack`, `0.12 = suspended halo`, `1 = dispersed`), `timeScale`, `crackOpacity`, `paneIndex`.
- **reprojection_examples:**
  - Freeze `burstProgress = 0.09` inside a `6-frame` `stark-flash` interjection right on a loud snare hit or interrupted syllable, returning instantly to the intact room on the next frame.
  - Use `ttillberg`'s parallel cracked glass panes as museum vitrines or observatory lenses seen in deep parallax as a calm dolly creeps sideways through an otherwise silent corridor.
  - Apply subtle hairline fracture masks only (`burstProgress = 0.0`) onto a backlit frosted indicator panel that spreads one new fault line on every successive cut back to it.
- **determinism_notes:** Pre-compute shard geometry, centroids, velocities, and rotation axes once during `init()` using `CF.util.rng(seed)`. Evaluate exact ballistic pose analytically as a function of `max(0, localT - impactTime)` — zero physics integration state, 100% deterministic under `seek(t)`.
- **cost_budget:** Low–medium (150–400 merged/instanced shards; avoid heavy overlapping transmission passes on SwiftShader by preferring crisp specular + Fresnel reflection + low opacity).
