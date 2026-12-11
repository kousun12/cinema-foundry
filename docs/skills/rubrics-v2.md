---
name: cinema-foundry-rubrics
description: Pinned 0-10 visual and story critic rubrics, defect checklists, and proxy caveats for Cinema Foundry v2 gates.
---

# Cinema Foundry v2 — Pinned Critic Rubrics (`0–10` Scale)

**CRITICAL SCALE RULE:** Every single numeric score MUST be a finite number on **`[0.0, 10.0]`** (`0` = broken/empty, `5` = passable student work / neat cliché, `7` = strong authored short, `8.5+` = festival-caliber memorable filmmaking). `cinema-foundry-promotion` rejects scores outside `[0, 10]`. Always calibrate against the film's **own declared `temperament` and intent**.

**PROXY CAVEAT RULE:** Both Critics must explicitly note in findings what automated proxies *cannot* observe directly (real-time 60 fps motion feel, live audio listening / musical emotion / timbre—audio is inspected via score brief, metrics, raw-take STT, and `timeline-strip.png`).

## 1. Anchor Attachment Mandate (Stages 6a & 6b)
Every Stage 6a (`look`) **and** Stage 6b (`edit` / final cut) Visual Critic invocation MUST attach:
1. The **locked Stage 2 Bible**
2. **All Stage 5 target look-dev keyframes (`kf01–kf03`)** for direct side-by-side comparison
3. Current QA proxy sheets (`contact-sheet.png`, `cut-pairs.png`, `thumb-320.png`, `motion-strip.png`, `timeline-strip.png`, close-ups, and on rounds `r > 1`, `before-after.png`)

Transport: pass Knowledge file IDs directly as `{"type": "file", "file_id": "kb_fil_..."}` for stateless `zo.model.generate_text`, or `zo-upload://` `resource_link`s for persistent `zo.agent.send` (never inline base64—HTTP 403). `cinema-foundry-promotion` refuses Stage 6/7 `visual_critic` approval unless `attached_bible: true` and `attached_keyframes: true`.

## 2. Story Critic Axes (`google/gemini-4-neon` · `xhigh`, read-only)
Used at Stage 1 (concepts), Stage 2 (Bible), Stage 3 (shot sheet), Stage 4 (score/VO plan), Stage 6a (film-vs-Bible), and Stage 6b (final cut):
- **`meaning_and_subtext`** (`0–10`) — controlling tension, thematic resonance, hidden coherence, and rewatch pull. Rewards deliberately oblique or inscrutable work that obeys rigorous internal logic; penalizes both spoon-feeding and empty randomness.
- **`editing_and_rhythm`** (`0–10`) — pacing contrast (rapid bursts vs. earned `hold: true` cold holds), cut friction / Kuleshov juxtaposition, J/L-cuts, entering late / leaving early, shot necessity (no slack).
- **`voice_and_sound_interplay`** (`0–10`) — score arc, silence pockets, off-screen sound, and (when spoken) voice distinctiveness, multi-speaker overlap/interrupt timing, and non-redundancy with visuals.
- **`originality_and_taste`** (`0–10`) — anti-cliché, anti-neat-fable, anti-screensaver, formal boldness, craft density per screen-second, and **reprojection audit** (if a catalog primitive is used, did it dissolve into the world's story or sit in a void like a demo?).

## 3. Visual Critic Axes (`openai/gpt-6.2-astra` · `xhigh`, read-only)
Used at Stage 6a (`look`) and Stage 6b (`edit` / final cut), comparing side by side against Stage 5 target keyframes:
- **`framing_and_depth`** (`0–10`) — silhouette clarity, foreground/midground/background layering, negative space, scale cues, camera perspective.
- **`lighting_and_materiality`** (`0–10`) — motivated key/fill/rim hierarchy, PMREM PBR reflections, shadow grounding, roughness variation, zero "WebGL plastic" or crushed linear blacks.
- **`post_and_color_craft`** (`0–10`) — `AgX` tonemapping balance, warm halation restraint, DoF focus discipline, intentional palette harmony or sharp structural `postPreset` breaks across cuts.
- **`keyframe_and_bible_fidelity`** (`0–10`) — honest match to Stage 5 look-dev target mood, detail density, and palette (call out regression plainly—do not inflate!).
- **`motion_and_editing_continuity`** (`0–10`) — choreography readability across `motion-strip.png` (respecting declared `hold: true` frames), clean `cut-pairs.png` (`-1f | +0f`) without post dropout frames, purposeful camera variety.
- **`typography_and_readability`** (`0–10`) — hierarchy, contrast, margins, and crisp legibility at `320×180` (`thumb-320.png`) for title cards, diegetic text, and rapid intertitles.
- **`asset_integration_and_hygiene`** (`0–10`) — seamless fit of any CC0 textures/models, generated plates, and catalog primitives; zero broken seams, artifacts, or placeholder look.

## 4. Mandatory 6-Item HTML/WebGL Defect Checklist (Visual Critic, Stages 6a & 6b)
Must emit explicit `"pass"` or `"fail"` (plus offending shot ID / timestamp when failed) for every key:
1. `z_fighting_normals` — Z-fighting, coplanar flicker, inverted face normals, or detached/acne shadows.
2. `aliasing_shimmer` — severe jagged edges, hairline line flicker, or distracting moiré/shimmer.
3. `thumbnail_text_legibility` — clipped, mirrored, low-contrast, or unreadable text/intertitles on `thumb-320.png`.
4. `floating_interpenetration` — props floating above ground plane without contact shadow, or accidental mesh clipping.
5. `placeholder_primitives` — raw unstyled cubes/spheres/cylinders breaking the declared visual register.
6. `cut_gamma_seek_continuity` — linear/sRGB crush, post-pass dropout frames on `cut-pairs.png`, title-card fade bleed, or failed out-of-order `seek(t)` determinism.

## 5. Pass Thresholds (Default Guidance)
- **Stage 2 (Bible) / Stage 3 (Shot sheet) / Stage 4 (Score):** all applicable Story Critic axes `>= 7.5`, zero hard lint failures, `verdict == "approve"`.
- **Stage 6a (Look) & Stage 6b (Final cut):** mean `>= 7.5`, no individual axis `< 6.5`, all 6 defect checklist items `"pass"` for unconditional approval, both `visual_critic` and `story_critic` returning `verdict == "approve"`. On `revise`, return **at most 3–5 decisive, concrete notes** + a `preserve_list` so working shots don't regress, and attach `before-after.png` on round `r + 1`.
