# `pre-solved-choreography` — Whole-Piece Motion Plan → Pure `pose(t)` Presentation

- **id:** `pre-solved-choreography`
- **license_tier:** `concept-only` (clean-room architectural pattern — **zero** source code, models, or audio copied)
- **source_ref:**
  - `csimpkins22/mechanical-pianist` (no license / all rights reserved; upstream architectural concept only: `interpretation → performance → presentation`).
- **essence:** Never animate responsive mechanisms or articulated props by chasing the *current* beat reactively after it already fired (that feels robotic, laggy, and stateful). Split complex choreography into three pure data layers executed before frame 0:
  1. **Event sheet (`interpretation`):** read the complete locked `audio_grid.json` (every beat, onset, RMS drop, and word timestamp across `[0, D]`) and assign each upcoming event to a physical actor/actuator (left vs. right relay, shutter bay, stamp arm, spotlight yoke, pendulum latch) respecting physical spacing/cooldowns.
  2. **Solved trajectory plan (`performance`):** given *both* the previous and next target for each actuator, pre-compute smooth anticipation lift-off (`t_hit - 0.18 s`), ballistic arrival exactly *at* `t_hit`, contact hold/recoil/follow-through, and clearance arcs between neighbors.
  3. **Stateless presentation (`presentation`):** `render(localT, ctx)` simply binary-searches the pre-solved track array to evaluate exact `pose(t)` + secondary coupled mechanics (depressed latch → spring compression → dust puff → reflection shift). Because `presentation` consumes pure poses, alternate cameras, `postPreset` styles, and Stage 6b `edit.json` re-cuts require zero choreography changes.
- **control_knobs:** `anticipationSec`, `recoilAmp`, `damping`, `actuatorSpread`, `styleLayer`.
- **reprojection_examples:**
  - A bank of brass telegraph armatures, pneumatic archive shutters, or surveillance spotlight yokes begins swiveling and lifting *200 ms before* each spoken word or percussion hit lands, clicking dead-on the transient.
  - Coupled secondary mechanics in a close-up: a toggle switch doesn't just teleport down—a spring arcs, an amber filament lags `60 ms` behind thermal turn-on, and a nearby analog needle overshoots and settles deterministically.
  - Pair with optional build-time assertion checks (e.g. verifying resting props touch `y = floorY` within `±2 mm` and articulated arms don't clip adjacent rails).
- **determinism_notes:** Pre-solving the entire `[0, D]` event schedule deterministically inside `init()` makes arbitrary forward/backward `seek(t)` instantaneous (`O(log N)`) and mathematically identical across runs.
- **cost_budget:** Very low (`< 2 ms` startup solve for hundreds of events; near-zero per-frame overhead).
