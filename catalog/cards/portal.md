# `portal` — Windowed World Transitions & Nested Atmospheres

- **id:** `portal`
- **license_tier:** `code-reusable` (MIT)
- **source_ref:**
  - `spite-codevember-2026/29/` — continuous flight chaining distinct 3D worlds through framed portals, each owning its own palette, sky, and lighting (WebGL2 `r187`, MIT).
  - `ttillberg-codevember-2026/29/` — stepping straight through a framed painting in a quiet gallery into a stylized impressionist world whose palette and breakup shift continuously with camera depth (MIT).
- **essence:** Render **Scene B** from the matched virtual camera into an off-screen `WebGLRenderTarget` (or mask it via a WebGL stencil aperture drawn by the doorway/mirror/frame mesh), then map it in screen space (`uv = gl_FragCoord.xy / uRes`) onto a diegetic frame sitting physically inside **Scene A** (a doorway, elevator threshold, security monitor, framed canvas, envelope window, or open vault). Pushing through `z = z_portal` hands full-screen control cleanly to Scene B with zero crossfade soup.
- **control_knobs:** `portalOpen` (`0..1`), `approachDepth` (distance to threshold crossing), `frameGlow`, `stylizeInside` (blends painterly/riso look strictly inside Scene B).
- **reprojection_examples:**
  - A sterile beige conference room contains one matte-black glass inspection slit; instead of an adjacent office, the slit holds a sun-bleached sodium desert shifting in exact parallax as the camera tracks sideways.
  - Step straight into a framed archival schematic on a wall whose interior snaps from `filmic-optical` into `ink-plate` on the frame crossing.
  - Use a razor-thin vertical crack of an opening door to preview the final shot's daylight palette during an otherwise claustrophobic dark Act I.
- **determinism_notes:** Render `rtB` (Scene B) immediately before `sceneA` inside the same `render(localT, ctx)` call—never recycle last frame's render target so there is zero 1-frame lag and zero out-of-order `seek(t)` mismatch.
- **cost_budget:** Medium (doubles draw calls while portal occupies significant screen area; render `rtB` at 0.75× when the doorway fills `< 40%` of the frame).
