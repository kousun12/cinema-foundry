# `echo` — Impulse-Driven Echolocation Reveal & CRT Loopback

- **id:** `echo`
- **license_tier:** `code-reusable` (MIT; `akella` concept-only — never copy `akella*.glb` scans)
- **source_ref:**
  - `spite-codevember-2026/22/` — endless dark architectural labyrinth illuminated solely by expanding spherical acoustic wavefronts radiated from call origins, picking out edges, normals, and depth before decaying back into blackness (WebGL2 `r187`, MIT).
  - `ttillberg-codevember-2026/22/` — phosphor CRT screen with scanline decay, curvature, and tactile paper desk clutter framing a recursive command loop (MIT).
- **essence:** Pass an array of up to 4 deterministic pulse events `uPulses[4] = vec4(origin.xyz, ageSec)` into architectural shaders (or reconstruct world position from the depth buffer). Light each fragment with a tight advancing shell band `band = exp(-pow((dist - age * speed) / width, 2.0)) * decay(age)` multiplied by surface normal curvature/Fresnel and floor grid seams. Everything outside the ring stays true ink-black darkness—so sound literally carves geometry into existence.
- **control_knobs:** `waveSpeed`, `ringWidth`, `decaySec`, `pulseOrigins`, `edgeBias`, `ambientFloor`.
- **reprojection_examples:**
  - Wire `uPulses` directly to **`audio_grid.json` word timestamps** (or bass transients): an entire vaulted archive stays pitch black until each spoken syllable fires a cold white radar ring exposing columns, stacked dossiers, and a hidden door half a second later.
  - During a montage interjection cut, swap a normally lit architectural hall into an `echo` wireframe-band pulse centered on a ringing phone or ticking relay.
  - Pair a single distant expanding wave inside a silent `hold: true` frame to draw the eye toward something emerging far down a corridor.
- **determinism_notes:** Derive `ageSec = ctx.t - eventTime` directly from locked `audio_grid.json` onsets/word starts (filtering `0 <= ageSec <= maxAge`) — never maintain a mutable runtime ring buffer of triggered waves, so `seek(t)` forwards or backwards yields the exact same wavefront radius.
- **cost_budget:** Low (a handful of vector distances in GLSL; very fast on SwiftShader and razor-sharp under `AgX` + `UnrealBloom`).
