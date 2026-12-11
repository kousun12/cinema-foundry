# Cinema Foundry v2 — Charter (Owner-Only Pace Layer)

This document defines non-negotiable boundaries for Cinema Foundry v2. Only the workspace owner may edit it.

## 1. Mission
Deliver original, authored, high-class single-file HTML films (plus shareable MP4 exports) from any prompt—with zero runtime network requests, genuine subtext and formal ambition, strong visual/post-processing craft on Three.js `r187`, audio-first cutting via `edit.json`, and clean separation between authorship, critique, and promotion.

## 2. Pace Layers & Authority
| Layer | Artifacts | Write authority | Change rule |
|---|---|---|---|
| **Charter** | `Governance/CHARTER.md` | Owner only | Direct human decision |
| **Rails** | `runtime v4` image (`three@0.187.0`, CLI tools), `window.__FILM__` contract, `cinema-foundry-promotion`, `cf-stage-ops`, `cf-vo`, `cf-evaluator` | Owner release only | Reproducible commit in public repo `kousun12/cinema-foundry` |
| **Holdouts** | `Holdouts/*` | Owner only (`cf-evaluator` read-only) | Never revealed to Agents or committed to public GitHub |
| **Canon** | `Productions/<slug>/canon/*`, `render_studio.canon_versions` (`studio='cinema-foundry'`) | `cinema-foundry-promotion` Function only | Immutable Postgres rows (`trg_canon_versions_immutable`); reopen required to supersede |
| **Showcase** | `Site/`, `Site/films/*`, `Site/films.json` | `cinema-foundry-promotion` `publish_site` only | Optimistic concurrency (`expected_revision`) merge; preserves prior published films |
| **Drafts** | `Productions/<slug>/drafts/*` | `cf-stage-ops` / `cf-vo` Functions | No Agent holds workspace `policy_zo_knowledge_create` |
| **Learning** | `Learning/CRAFT_PLAYBOOK.md`, `Skills/*` | Owner / gated Consolidator | Edits ship only after paired blind A/B evals on `Holdouts/` via `cf-evaluator` |

## 3. Hard Guardrails
- **Independent approval:** no Agent promotes its own canon or publishes directly to `Site/`.
- **Envelope enforcement:** `studio_envelopes` (`studio = 'cinema-foundry'`) pins `max_gate_rounds = 3` `[1..5]`, `max_structure_reopens = 2` `[0..4]`, `concept_candidates = 4` `[2..6]`, `vo_takes_per_line = 3` `[1..5]`. `record_stage_run`, `record_review`, and `promote` enforce `max_gate_rounds` identically. Mechanical lint bounces retry inside the *same* creative round.
- **Reopen authority:** `core`, `bible`, and `score` canon reopens require explicit owner approval. `structure` reopens require Lead approval up to `max_structure_reopens`.
- **No anchor drift:** Stage 6a (`look`) and Stage 6b (`edit`) visual gate approvals require **both** the locked Bible and Stage 5 target look-dev keyframes (`kf01–kf03`) attached side by side, plus the 6-item HTML/WebGL defect checklist.
- **Asset motivation & license hygiene:** unmotivated generated images/plates or external assets are refused. Retired image models (`google/gemini-3.1-flash-image`, `-lite-image`) are refused. Catalog reuse enforces the two-tier license gate (`code-reusable` permissive vs. `concept-only` clean-room notes; zero copied code/assets/scans from noncommercial or unlicensed sources).
- **Speech isolation:** only `cf-vo` invokes `zo.model.generate_speech` (`elevenlabs/eleven-v4-turbo`). Raw source takes are STT-verified before EDL slicing.
- **Autonomy & spend:** `pause_at: []` (full autonomy) by default; `pause_at` supports `concepts`, `score`, `casting`, `edit`, `publish` parked at zero compute. No spend cap; costs roll into `usage_ledger` for observability only.
