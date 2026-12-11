# `melt` — Viscous Slump, Drips & Subsurface Softening

- **id:** `melt`
- **license_tier:** `code-reusable` (MIT; `akella` concept-only)
- **source_ref:**
  - `spite-codevember-2026/3/` — rigid subject slowly overtaken by a glossy flowing liquid envelope (WebGL2 `r187`, MIT).
  - `mrdoob-codevember-2026/03/` — wax sculpture slumping downward with pooling collar formation at its resting plane (MIT).
  - `ttillberg-codevember-2026/03/` — backlit translucent ice/berry bar blending crisp geometry edges into soft wet optical transmittance as heat progresses (MIT).
  - `akella/codevember-2026` (`03-melt`, `concept-only`) — offline-baked relief/SDF scalar field driving smooth vertical displacement and detached droplets cleanly at runtime.
- **essence:** Displace vertices downward proportional to height-above-floor and low-frequency angular noise (`dy = -max(0, meltFront - y_norm) * lobe(theta)`), flare vertices radially as they approach the ground plane to suggest conserved volume pooling (`r += poolBand(y)`), drop roughness from matte (`0.75`) to lacquered wet (`0.08`) inside the advancing melt mask, and emit narrow vertical bead/drip tendrils with clearcoat specular peaks.
- **control_knobs:** `meltProgress` (`0..1`), `wetBandWidth`, `dripSpeed`, `poolSpread`, `heatAxis`.
- **reprojection_examples:**
  - An authoritative marble bust or brass corporate seal in the background of an interview frame stays sharp on Cut 1, shows a hairline glossy sheen at its brow on Cut 5, and pools subtly across its walnut baseplate by the closing cold hold.
  - Condensing lacquer drips crawl down a backlit vertical server monolith during a low-frequency bass drop.
  - Pair a high-roughness chalky top zone with wet crimson/amber clearcoat creeping along the seams of an architectural arch.
- **determinism_notes:** Vertex-shader displacement + analytic pooling + periodic modulo drips driven strictly by `uMelt = params.meltProgress` and `localT` are stateless and exact on every `seek(t)`. Recompute perturbed normals in the vertex/fragment shader (`dFdx`/`dFdy` or finite difference) so specular highlights track the glossy waves.
- **cost_budget:** Low–medium (vertex displacement on subdivided hero meshes + cheap `MeshPhysicalMaterial` `clearcoat: 1.0`).
