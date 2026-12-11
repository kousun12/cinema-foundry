# `dissolve` — Progressive Flaking, Curl-Wind Disintegration & Eroding Shells

- **id:** `dissolve`
- **license_tier:** `code-reusable` (MIT)
- **source_ref:**
  - `spite-codevember-2026/30/` — solid carved sculpture drying, cracking, and peeling away into fluttering ash/confetti carried off on a directional wind field (WebGL2 `r187`, MIT).
  - `ttillberg-codevember-2026/30/` — porous multi-color solute eroding inward from exterior corners inside crisp glossy acrylic and brushed stainless framing (MIT).
- **essence:** Pair a travelling signed sweep plane `front = dot(worldPos, sweepDir) + fbm(worldPos * freq) * roughness` with two synchronized elements:
  1. **Solid surface discard/erosion:** discard fragments where `front < threshold`; right along the narrow band `0 <= front - threshold < rimW`, char darkening outward (or flash warm glowing ember/oxidized chalk) so the vanishing seam reads as physical material thickness rather than an alpha wipe.
  2. **Detached flakes (`InstancedMesh`):** seed tiny curved polygonal wafers over the mesh surface at `init()`; each flake remains locked at scale `0` while ahead of `front`, pops into existence with curl-like sinusoidal helical flutter (`pos = p0 + wind * age^1.35 + swirl(seed, age)`) as `front` crosses it, and shrinks away after `lifeSec`.
- **control_knobs:** `dissolveProgress` (`0 = intact`, `1 = gone`), `sweepDir`, `rimColor`, `windVector`, `flakeScale`.
- **reprojection_examples:**
  - Keep `dissolveProgress` crawling almost imperceptibly (`0.08 → 0.22`) along the leeward edge of a stone monument across a 6-second dialogue hold so viewers notice the disintegration halfway through the sentence.
  - Strip away a crisp outer facade wall via a fast horizontal flake sweep during a transition beat to expose raw steel armature behind it.
  - Pair `dissolve` rim glow (`emissiveIntensity: 3.0`) with `filmic-optical` warm halation for smoldering archival paper edges.
- **determinism_notes:** Every flake computes `age = (threshold(localT) - flakeBirth[i]) / speed` strictly as a closed-form expression from `localT` and `params.dissolveProgress`. Instant exact match under random-access `seek(t)`.
- **cost_budget:** Low–medium (300–900 instanced 2-triangle flakes + lightweight GLSL `onBeforeCompile` / custom fragment noise).
