# `veil` — Concealing Cloth, Tension Over Hidden Forms & Glass Partitions

- **id:** `veil`
- **license_tier:** `code-reusable` (MIT)
- **source_ref:**
  - `spite-codevember-2026/25/` — fine translucent cloth draped snugly over a concealed shifting silhouette underneath (WebGL2 `r187`, MIT; **exclude** the third-party CC BY skull mesh—reproject onto original procedural/CC0 forms).
  - `ttillberg-codevember-2026/25/` — orthographic split-level architectural rooms where colored fabric drapes drift behind crisp glass partitions (MIT).
- **essence:** Withholding is stronger than showing. Drape a subdivided high-sheen (`MeshPhysicalMaterial` `sheen: 0.9`, subtle subsurface translucency/Fresnel rim) sheet over an implicit heightfield representing one or more hidden objects (`z = max(drapeSurface(x,y,t), smoothMax(hiddenSDF(x,y,t), softness))`), layering fine harmonic wind-pleat ridges radiating outward from contact peaks where the fabric pulls tight.
- **control_knobs:** `drapeTightness` (`0 = loose unrecognizable shroud`, `1 = taut pressing contour`), `windAmp`, `sheenOpacity`, `hiddenTurn` (subtle rotation/press beneath cloth).
- **reprojection_examples:**
  - A shrouded monument or prototype chassis dominates a sunlit hall under an overcast skylight; throughout Act I the cloth merely breathes in the draft while voice-over claims "nothing inside has changed," then tightens fractionally on Act II's close-up to betray an angled ridge underneath.
  - Translucent frosted dust-sheets hang in rows across a decommissioned data floor (`ttillberg` layered-partition staging), giving soft foreground parallax depth and concealing most of the distant moving light.
- **determinism_notes:** Implicit `smoothMax` heightfield draping + multi-frequency travelling wind folds computed analytically in the vertex shader (or CPU attribute rebuild from `localT`) with finite-difference normals avoids stateful Verlet cloth drift while preserving crisp tension ridges under random `seek(t)`. (If full cloth sim is ever needed, pre-bake fixed frames at `init()`.)
- **cost_budget:** Low–medium (80×80 subdivided grid ≈ 12.8k triangles; brisk on SwiftShader).
