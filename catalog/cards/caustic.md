# `caustic` — Progressive Acid Etching & Refracted Light Nets

- **id:** `caustic`
- **license_tier:** `code-reusable` (MIT)
- **source_ref:**
  - `spite-codevember-2026/10/` — procedural multi-field heightmask driving acid etching into polished metal / cloisonné enamel blanks, shifting depth, roughness, rim tarnish, and fume wisps (`fields.js`, `fumes.js`, WebGL2 `r187`, MIT).
  - `mrdoob-codevember-2026/10/` — sunken architectural observatory bathed in shimmering projected underwater light caustics (MIT; port caustic field shader to GLSL).
- **essence:** Two complementary mechanisms under one word:
  1. **Surface etching (`spite/10`):** drive a continuous threshold `etchDepth` across a layered FBM + pattern scalar field to carve stepped relief terraces, putting dark matte oxidized residue in the etched basin, a razor-bright foaming/tarnished highlight ring right along `abs(field - threshold) < eps`, and mirror-polished metal on the untouched islands.
  2. **Projected caustic light (`mrdoob/10`):** evaluate animated dual-octave Voronoi ridge / warped-wave interference projected in world-space downward/sideways axes and add it exclusively to surfaces facing the light source so massive stone rooms breathe with living refracted water light.
- **control_knobs:** `etchProgress` (`0..1`), `ridgeSharpness`, `causticIntensity`, `causticScale`, `flowAngle`.
- **reprojection_examples:**
  - **Etching:** an extreme macro insert of an embossed treaty plate or brass serial badge silently dissolving line by line while an off-screen announcer speaks of permanence.
  - **Projected caustics:** wash faint cool teal-white caustic filaments high across the concrete ceiling soffits of an underground bunker, implying a vast unseen reservoir directly overhead without ever showing the water.
- **determinism_notes:** Both analytic world-space caustic projection and thresholded procedural heightfield maps baked into a `CanvasTexture`/`DataTexture` at `init()` evaluate purely from `localT` — zero frame-history state, 100% deterministic under `seek(t)`.
- **cost_budget:** Low (`onBeforeCompile` or custom `ShaderMaterial` + optional `heightmap-to-normal.js` from `spite/shaders/`).
