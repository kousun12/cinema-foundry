# `fumes-spore` — Volumetric Light Shafts, Suspended Particulates & Soft Plumes

- **id:** `fumes-spore`
- **license_tier:** `code-reusable` (MIT)
- **source_ref:**
  - `spite-codevember-2026/16/` — backlit drifting spore colony suspended inside diagonal light shafts (WebGL2 `r187`, MIT).
  - `spite-codevember-2026/modules/fumes/` — lightweight layered soft smoke/fume plume helper (MIT).
  - `mrdoob-codevember-2026/16/` — translucent glowing amber fins over dark matte ground surrounded by hovering motes (MIT).
  - `ttillberg-codevember-2026/16/` — low worm's-eye depth staging through dense dark foreground groundcover toward a glowing dusk horizon (MIT).
- **essence:** Empty CG air immediately exposes synthetic geometry. Anchor atmosphere with three cheap deterministic layers: (1) tilted additive double-sided **light-shaft cards/cones** shaded with soft grazing Fresnel fade (`pow(abs(dot(N, V)), 2.2)`), axial falloff, and slow scrolling striped FBM gobo streaks so beam edges never look like hard geometry; (2) **instanced micro-motes** masked so particles brighten sharply only while drifting *inside* the beam volume; and (3) low drifting layered billboard **fume curls** hugging floors or heated vents.
- **control_knobs:** `shaftOpacity`, `shaftAngle`, `dustDensity`, `driftSpeed`, `beamColor`, `plumeRise`.
- **reprojection_examples:**
  - Cut a brutalist skylight hall in half with two dusty razor-sharp additive shafts angled across dark travertine pillars—giving instant aerial perspective, scale, and gentle living motion even during quiet observational shots.
  - Faint backlit vapor rising off a hot vacuum valve, stamped metal plate, or porcelain cup turns a static close-up tactile and weighted.
- **determinism_notes:** Never accumulate `pos += vel * dt`. Parameterize every spore and smoke billboard analytically: `p(i, t) = wrapBox(p0[i] + vel[i] * t + curlOffset(p0[i], t * freq))` with alpha tapered softly near box boundaries so particles enter/exit seamlessly on any `seek(t)`.
- **cost_budget:** Low (3–8 volumetric beam meshes with `depthWrite: false` + 150–400 `Points`/`InstancedMesh` motes).
