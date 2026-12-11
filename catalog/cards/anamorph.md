# `anamorph` — Viewpoint-Locked Alignment & Camera Projection

- **id:** `anamorph`
- **license_tier:** `code-reusable` (MIT; `akella` concept-only — never copy `akella*.glb` scans)
- **source_ref:**
  - `spite-codevember-2026/26/` — real 3D sculptural fragments offset along camera-origin projection rays (`p_i = origin + k_i * (target_i - origin)`) and scaled proportionally (`s_i = k_i`) so they read as scattered architectural debris everywhere except one exact vantage point where they snap into an impossible figure (WebGL2 `r187`, MIT).
  - `ttillberg-codevember-2026/26/` — camera-angle 1:1 UV projection linking folded planar facades into a brand-new underlying interior with zero visual cut (MIT).
- **essence:** Project any emblem, letterform, archway, or impossible silhouette outward along rays cast from a designated "truth camera" `(C*, dir*)`. Place each piece at a distinct depth multiplier `k_i ∈ [0.45, 2.6]` and scale it by `k_i`. From off-axis cameras the space feels genuinely monumental, inhabited, and chaotic; as the lens arcs through `C*`—or on a deadpan jump cut straight onto `C*`—the room clicks effortlessly into one sharp graphic truth.
- **control_knobs:** `orbitOffset` (`0 = exact alignment lock`, `> 0 = dispersed parallax`), `depthSpread`, `snapSharpness`, `revealHold`.
- **reprojection_examples:**
  - Suspended industrial cable trays, warning slats, and steel girders spanning an atrium drift from incomprehensible warehouse geometry into a stark corporate seal for exactly 12 frames (`hold: true`), before a lateral smash-cut breaks the illusion back into ordinary scaffolding.
  - A painted red caution bar spanning three separated hallway pillars aligns into a single censorship strike across a distant framed portrait only when the camera finishes its low push-in.
  - Use a sudden `1-frame` cut from off-axis (`orbitOffset = 0.7`) to locked (`orbitOffset = 0.0`) inside a montage for instant Kuleshov snap without cheesy morph effects.
- **determinism_notes:** Pure ray-scaling math computed once at `init()`; camera coordinates come strictly from `localT` and `params.orbitOffset`. Zero temporal state, exact under `seek(t)`.
- **cost_budget:** Very low (`< 2 KB` JS, standard opaque PBR geometry — zero post-processing overhead).
