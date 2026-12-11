# `tesseract` — Recessed Infinity Cavities, Tube Area Lights & 4D Projection

- **id:** `tesseract`
- **license_tier:** `code-reusable` (MIT)
- **source_ref:**
  - `spite-codevember-2026/8/` — Anthony James-style dark mirror polyhedra creating seemingly infinite receding LED edge lattices inside compact welded frames (WebGL2 `r187`, MIT).
  - `mrdoob-codevember-2026/08/` — Nonotak-inspired luminous geometric rig illuminating raw industrial dark concrete via sharp rectangular/tube area lighting (MIT; pairs natively with `RectAreaLight` + `RectAreaLightUniformsLib` in `cf-three.mjs`).
  - `ttillberg-codevember-2026/08/` — true 4D-rotated hypercube (`XW`/`YW`/`ZW` planar rotations + perspective divide `wScale = d / (d - p.w)`) projected into moving precision strut/joint hardware (MIT).
- **essence:** Three razor-sharp high-fashion lighting/spatial motifs:
  1. **Infinity recess:** instantiate `12–28` exponentially attenuated inner edge frames stepping inward inside a dark brushed-steel aperture behind smoky reflective glass (cheaper and cleaner than recursive raytracing, reads convincingly at any angle via clamped stencil/backface shell).
  2. **Architectural tube/bar lights:** skinny high-emissive bars (`emissiveIntensity: 4–8`) paired with matched `RectAreaLight` planes throwing long crisp specular streaks across wet asphalt, smoked oak, or brushed aluminum.
  3. **True 4D extrusion:** project 16 vertices and 32 edges of a rotating 4-polytope onto cylindrical steel struts whose joints articulate mechanically like a real optical instrument rather than floating wireframe neon.
- **control_knobs:** `xwAngle`, `zwAngle`, `recursionDepth`, `lightIntensity`, `strobeGate` (keyable to `audio_grid.json` downbeats or silence blackouts).
- **reprojection_examples:**
  - Embed an infinity mirror shaft straight *downward* into the center of a solemn dark boardroom table so characters/cameras peer into bottomless glowing bureaucracy.
  - Mount Nonotak-style pulsed vertical light gates along a raw concrete bunker tunnel that fire sequentially off `audio_grid.json` onsets behind dark foreground silhouettes.
- **determinism_notes:** Pure trigonometric 4D rotation matrices, instanced recessed frames, and `audio_grid.json` gate lookups are 100% stateless and bit-reproducible under `seek(t)`.
- **cost_budget:** Low (instanced struts + 2–4 `RectAreaLight`s; keep `emissiveIntensity` calibrated for `AgX` highlight roll-off + warm halation instead of smeared neon bloom).
