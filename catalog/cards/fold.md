# `fold` — Flat-to-3D Structural Folding & Projection

- **id:** `fold`
- **license_tier:** `code-reusable` (MIT; `akella` concept-only)
- **source_ref:**
  - `spite-codevember-2026/1/` — rigid dihedral hinge-tree folding paper polyhedra from flat 2D nets (WebGL2 `r187`, MIT).
  - `mrdoob-codevember-2026/01/` — translucent plastic sheet folding endlessly onto itself via soft cloth constraints (`cloth-simulation.js`, `plastic.js`, MIT; port shaders to GLSL).
  - `ttillberg-codevember-2026/01/` — duplex pre-cut origami sheet folding into a white paper house with camera-locked 1:1 UV projection chaining straight into the next house (MIT).
  - `akella/codevember-2026` (`01-fold`, `concept-only`) — crease-line animation & material contrast.
- **essence:** Collapse the boundary between 2D diagram/document and 3D architecture. Either rotate a parent-child hierarchy of planar faces around shared hinge edges (`angle = dihedral * ease(progress)`), fold a thin specular dielectric membrane under gravity/constraints, or bake screen-space camera UVs onto creased geometry so a flat card suddenly opens into depth.
- **control_knobs:** `foldProgress` (`0..1`), `stagger` (per-depth delay across hinge tree), `creaseRadius` (sharp architectural vs. papery curve), `faceThickness`.
- **reprojection_examples:**
  - On a hard cut, an institutional courtroom floor hinges upward along painted seams into an ordinary cardboard archive box.
  - A folded bureaucratic memorandum opens smoothly into a brutalist ministry courtyard while retaining crisp printed typewriter text along its inner walls.
  - Translucent inspection sheeting drapes and collapses repeatedly over sealed evidence containers as an ominous macro insert (`0.6 s`).
- **determinism_notes:** Dihedral hinge-tree folding (`spite/1`) is purely analytic from `localT` — instantly exact under random `seek(t)`. Cloth self-folding (`mrdoob/01`) is stateful: pre-bake 60–120 vertex position keyframes at init (or approximate with layered travelling sine-crease deformations) so reverse seeking matches pixel-for-pixel.
- **cost_budget:** Low (hinge-tree < 120 triangles, `< 5 KB` JS; SwiftShader brisk).
