"""Cinema Foundry v2 Promotion Engine & Mechanical Stage Lints.

Deployed exclusively inside the isolated protected `cinema-foundry-promotion` Function
(never shared with Render Studio's deployment so Render Studio has zero write authority
on Cinema Foundry's `Site/`).

Fixes Render Studio v2's `max_gate_rounds` discrepancy:
  - `record_stage_run`, `record_review`, and `promote` ALL enforce `1 <= round <= max_gate_rounds`.
  - Mechanical bounces (`mechanical_bounce=True` for syntax/lint/meta-line errors) are tracked
    inside `stage_runs.metadata.mechanical_bounces` on the same creative `round` without
    consuming a creative gate round.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import urllib.request
import uuid
from fractions import Fraction
from typing import Any

STUDIO = "cinema-foundry"

STAGE_NAMES = {
    0: "intake",
    1: "concepts",
    2: "bible",
    3: "script",
    4: "score",
    5: "build",
    6: "look",
    7: "edit",
    8: "retrospective",
}

STAGE_CANON_LAYER = {
    0: "core",
    1: "core",
    2: "bible",
    3: "structure",
    4: "bible",       # Score reopen is owner-gated (mapped to DB check constraint 'bible' + reset_stage=4)
    5: "structure",
    6: "surface",
    7: "surface",
}

VALID_PAUSE_STAGES = frozenset({"concepts", "score", "casting", "edit", "publish"})
VALID_AUDIO_MODES = frozenset({"hybrid", "procedural"})
VALID_TRANSITIONS = frozenset({"cut", "dip", "fade_in", "fade_out", "match_cut", "smash_cut", "j_cut", "l_cut", "portal"})
LAYER_ORDER = {"core": 0, "bible": 1, "score": 1, "structure": 2, "surface": 3}
LAYER_TO_DB = {"core": "core", "bible": "bible", "score": "bible", "structure": "structure", "surface": "surface"}
LAYER_RESET_STAGE = {"core": 1, "bible": 2, "score": 4, "structure": 3, "surface": 6}

IMAGE_MODEL_CAPABILITIES: dict[str, dict[str, Any]] = {
    "google/gemini-nano-banana-3": {
        "supports_refs": True,
        "max_refs": 4,
        "aspects": {"21:9", "16:9", "8:1", "4:1", "4:3", "3:2", "1:1", "9:16", "3:4", "2:3", "1:4", "1:8", "5:4", "4:5"},
        "price_note": "$0.74 text / $0.98 +ref",
    },
    "openai/gpt-image-2.6-flare": {
        "supports_refs": False,
        "max_refs": 0,
        "aspects": {"3:2", "1:1", "2:3"},
        "price_note": "low-cost flare",
    },
    "openai/gpt-image-2.6-sunburst": {
        "supports_refs": False,
        "max_refs": 0,
        "aspects": {"3:2", "1:1", "2:3"},
        "price_note": "high-detail sunburst",
    },
    "bfl/flux-3.1-image": {
        "supports_refs": False,
        "max_refs": 0,
        "aspects": {"21:9", "16:9", "3:2", "4:3", "1:1", "3:4", "2:3", "9:16"},
        "price_note": "flux 3.1 prompt-only",
    },
    "bytedance/seedream-5.0-pro": {
        "supports_refs": False,
        "max_refs": 0,
        "aspects": set(),
        "price_note": "$0.06 (2048x2048 JPEG, no aspect_ratio)",
    },
    "recraft/recraft-v4.1": {
        "supports_refs": False,
        "max_refs": 0,
        "aspects": set(),
        "sizes": {"1024x1024", "1365x1024", "1024x1365", "1536x1024", "1024x1536", "1820x1024", "1024x1820"},
    },
}

RETIRED_IMAGE_MODELS = {
    "google/gemini-3.1-flash-image": "google/gemini-nano-banana-3",
    "google/gemini-3.1-flash-lite-image": "google/gemini-nano-banana-3",
    "openai/gpt-image-2.5-flare": "openai/gpt-image-2.6-flare",
    "openai/gpt-image-2.5-sunburst": "openai/gpt-image-2.6-sunburst",
}

SSML_TAG_RE = re.compile(r"<\s*/?\s*[a-zA-Z][^>]*>")
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
DEFECT_KEYS = ("z_fighting_normals", "aliasing_shimmer", "thumbnail_text_legibility", "floating_interpenetration", "placeholder_primitives", "cut_gamma_seek_continuity")


def canonical_sha256(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _parse_json(val: Any) -> Any:
    return json.loads(val) if isinstance(val, str) else val


def _is_int(v: Any) -> bool:
    return type(v) is int


def _res(errors: list[str], advisories: list[str], summary: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"passed": len(errors) == 0, "errors": errors, "advisories": advisories, "summary": summary or {}}


def validate_review_scores(scores: Any) -> Any:
    """Enforce explicit pinned 0..10 numeric bounds on all critic axis scores."""
    if scores is None:
        return {}

    def _chk(axis: str, v: Any) -> None:
        if v is None:
            return
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
            raise ValueError(f"score '{axis}' must be a finite number in [0, 10], got {v!r}")
        if not (0.0 <= float(v) <= 10.0):
            raise ValueError(f"score '{axis}' out of pinned bounds [0, 10]: {v!r}")

    if isinstance(scores, dict):
        for k, v in scores.items():
            _chk(str(k), v)
        return scores
    if isinstance(scores, list):
        for i, item in enumerate(scores):
            if not isinstance(item, dict) or "score" not in item:
                raise ValueError(f"scores[{i}] must contain 'axis' and 'score'")
            _chk(str(item.get("axis", i)), item["score"])
        return scores
    raise ValueError("scores must be a dict or list of {axis, score}")


def _lint_assets_and_externals(doc: dict[str, Any], errors: list[str], advisories: list[str]) -> tuple[int, int]:
    gen_assets = doc.get("generated_assets") or []
    if not isinstance(gen_assets, list):
        errors.append("generated_assets must be a list")
        gen_assets = []
    req = ("asset_id", "kind", "bible_ref", "shot_id", "why_generated", "consistency_plan", "prompt", "model")
    for i, ga in enumerate(gen_assets):
        if not isinstance(ga, dict):
            errors.append(f"generated_assets[{i}] must be an object")
            continue
        aid = ga.get("asset_id") or f"idx_{i}"
        for f in req:
            v = ga.get(f)
            if not isinstance(v, str) or not v.strip():
                errors.append(f"unmotivated generated asset '{aid}': missing '{f}'")
        model = ga.get("model", "")
        if model in RETIRED_IMAGE_MODELS:
            errors.append(f"generated asset '{aid}' uses retired model '{model}'; use '{RETIRED_IMAGE_MODELS[model]}'")
        cap = IMAGE_MODEL_CAPABILITIES.get(model)
        if cap:
            refs = ga.get("source_image_refs") or []
            if refs and not cap["supports_refs"]:
                errors.append(f"generated asset '{aid}' passes source_image_refs to prompt-only model '{model}'")
            elif refs and len(refs) > cap.get("max_refs", 0):
                errors.append(f"generated asset '{aid}' exceeds max_refs ({cap['max_refs']}) for '{model}'")
            ar = ga.get("aspect_ratio")
            if ar and cap["aspects"] is not None and ar not in cap["aspects"]:
                errors.append(f"generated asset '{aid}' unsupported aspect_ratio '{ar}' for '{model}'")
        if ga.get("sha256") and not SHA256_RE.match(str(ga["sha256"])):
            errors.append(f"generated asset '{aid}' sha256 must be 64 lowercase hex chars")

    ext_assets = doc.get("external_assets") or []
    if not isinstance(ext_assets, list):
        errors.append("external_assets must be a list")
        ext_assets = []
    for i, ea in enumerate(ext_assets):
        if not isinstance(ea, dict):
            errors.append(f"external_assets[{i}] must be an object")
            continue
        eid = ea.get("id") or f"ext_{i}"
        if ea.get("source") not in ("polyhaven", "ambientcg"):
            errors.append(f"external asset '{eid}' source must be 'polyhaven' or 'ambientcg'")
        if ea.get("kind") not in ("texture", "hdri", "model"):
            errors.append(f"external asset '{eid}' kind must be 'texture', 'hdri', or 'model'")
        elif ea.get("source") == "ambientcg" and ea.get("kind") != "texture":
            errors.append(f"external asset '{eid}' ambientcg supports texture only")
        if not isinstance(ea.get("motivation"), str) or not ea["motivation"].strip():
            errors.append(f"unmotivated external asset '{eid}': missing 'motivation'")
        if not ea.get("slug") or not isinstance(ea["slug"], str):
            errors.append(f"external asset '{eid}' missing slug")
        if ea.get("sha256") is not None and not SHA256_RE.match(str(ea["sha256"])):
            errors.append(f"external asset '{eid}' sha256 must be 64 lowercase hex chars")
        if "akella" in str(ea.get("slug", "")).lower():
            errors.append(f"external asset '{eid}' references prohibited personal scan slug")
    return len(gen_assets), len(ext_assets)


def run_cf_lint(stage: int, doc: dict[str, Any], canon_context: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(doc, dict) or not doc:
        return _res(["artifact must be a non-empty JSON object"], [])
    errors: list[str] = []
    advisories: list[str] = []
    canon = canon_context or {}

    if stage == 0:  # intake
        for f in ("piece_id", "title", "brief_text"):
            if not isinstance(doc.get(f), str) or not doc[f].strip():
                errors.append(f"intake missing required field: {f}")
        dur = doc.get("duration_seconds", 60)
        if not isinstance(dur, (int, float)) or isinstance(dur, bool) or not (10 <= float(dur) <= 600):
            errors.append("duration_seconds must be in [10, 600]")
        am = doc.get("audio_mode", "hybrid")
        if am not in VALID_AUDIO_MODES:
            errors.append(f"audio_mode must be one of {sorted(VALID_AUDIO_MODES)}")
        pa = doc.get("pause_at", [])
        if not isinstance(pa, list) or any(p not in VALID_PAUSE_STAGES for p in pa):
            errors.append(f"pause_at must be subset of {sorted(VALID_PAUSE_STAGES)}")
        return _res(errors, advisories, {"duration_seconds": dur, "audio_mode": am, "temperament": doc.get("temperament", "auto"), "pause_at": pa})

    if stage == 1:  # concepts
        pitches = doc.get("pitches")
        if not isinstance(pitches, list) or len(pitches) < 2:
            return _res(["concepts requires at least 2 pitches"], [])
        ids: set[str] = set()
        for i, p in enumerate(pitches):
            if not isinstance(p, dict):
                errors.append(f"pitches[{i}] must be an object")
                continue
            pid = p.get("id")
            if not isinstance(pid, str) or not pid or pid in ids:
                errors.append(f"pitches[{i}] missing or duplicate id")
            else:
                ids.add(pid)
            for f in ("title", "controlling_idea"):
                if not isinstance(p.get(f), str) or not p[f].strip():
                    errors.append(f"pitch '{pid or i}' missing {f}")
        sel = doc.get("selected_pitch_id")
        if sel is not None and sel not in ids:
            errors.append(f"selected_pitch_id '{sel}' not found in pitches")
        return _res(errors, advisories, {"pitch_count": len(pitches), "selected_pitch_id": sel})

    if stage == 2:  # bible
        for f in ("piece_id", "title", "theme_statement", "treatment"):
            if not isinstance(doc.get(f), str) or not doc[f].strip():
                errors.append(f"bible missing required field: {f}")
        for sec in ("visual_language", "sonic_language"):
            if not isinstance(doc.get(sec), dict) or not doc[sec]:
                errors.append(f"bible missing required object: {sec}")
        wc = len(str(doc.get("treatment", "")).split())
        if wc > 1600:
            advisories.append(f"advisory: bible treatment is {wc} words (target ~800-1,400 words to avoid LLM timeout bloat).")
        motif_ids: set[str] = set()
        for i, m in enumerate(doc.get("motifs") or []):
            if not isinstance(m, dict) or not m.get("id"):
                errors.append(f"motifs[{i}] missing id")
            elif m["id"] in motif_ids:
                errors.append(f"duplicate motif id: {m['id']}")
            else:
                motif_ids.add(m["id"])
        beat_ids: set[str] = set()
        for i, b in enumerate(doc.get("beats") or []):
            if not isinstance(b, dict) or not b.get("id"):
                errors.append(f"beats[{i}] missing id")
            elif b["id"] in beat_ids:
                errors.append(f"duplicate beat id: {b['id']}")
            else:
                beat_ids.add(b["id"])
        # Reprojection contract required whenever a film pulls a catalog primitive
        prims = doc.get("catalog_primitives") or []
        if not isinstance(prims, list):
            errors.append("catalog_primitives must be a list when provided")
            prims = []
        for i, cp in enumerate(prims):
            if not isinstance(cp, dict):
                errors.append(f"catalog_primitives[{i}] must be an object with reprojection contract")
                continue
            for rf in ("catalog_id", "dramatic_job", "transformation"):
                if not isinstance(cp.get(rf), str) or not cp[rf].strip():
                    errors.append(f"catalog primitive '{cp.get('catalog_id', i)}' missing reprojection field '{rf}'")
        sonic = doc.get("sonic_language") if isinstance(doc.get("sonic_language"), dict) else {}
        if sonic.get("uses_vo") is True and not str(sonic.get("vo_justification") or "").strip():
            errors.append("sonic_language.uses_vo is true without vo_justification")
        return _res(errors, advisories, {
            "temperament": doc.get("temperament", "auto"),
            "motif_ids": sorted(motif_ids),
            "beat_ids": sorted(beat_ids),
            "catalog_ids": [p.get("catalog_id") for p in prims if isinstance(p, dict) and p.get("catalog_id")],
            "word_count": wc,
        })

    if stage == 3:  # script / shot sheet (no minimum shot length floor — flashes & hold:true first-class)
        fps = doc.get("fps", {"numerator": 24, "denominator": 1})
        if not isinstance(fps, dict) or not _is_int(fps.get("numerator")) or not _is_int(fps.get("denominator")) or fps["numerator"] < 1 or fps["denominator"] < 1:
            errors.append("script fps must be rational {numerator, denominator} >= 1")
        elif Fraction(fps["numerator"], fps["denominator"]) > 240:
            errors.append("script fps exceeds 240")
        fc = doc.get("frame_count")
        if not _is_int(fc) or fc < 1:
            return _res(["script frame_count must be integer >= 1"], advisories)
        shots = doc.get("shots")
        if not isinstance(shots, list) or not shots:
            return _res(["script must contain non-empty shots list"], advisories)
        known_beats = set((canon.get("bible") or {}).get("beat_ids") or [])
        known_motifs = set((canon.get("bible") or {}).get("motif_ids") or [])
        cursor = 0
        sids: set[str] = set()
        for i, s in enumerate(shots):
            if not isinstance(s, dict) or not s.get("id"):
                errors.append(f"shots[{i}] missing id")
                continue
            sid = s["id"]
            if sid in sids:
                errors.append(f"duplicate shot id: {sid}")
            sids.add(sid)
            sf, ef = s.get("start_frame"), s.get("end_frame")
            if not _is_int(sf) or not _is_int(ef):
                errors.append(f"shot '{sid}' start_frame/end_frame must be ints")
            else:
                if sf != cursor:
                    errors.append(f"shot '{sid}' starts at {sf}, expected {cursor}")
                if ef <= sf or ef > fc:
                    errors.append(f"shot '{sid}' invalid range [{sf}, {ef}) within {fc}")
                cursor = ef
            for tk in ("transition_in", "transition_out"):
                tv = s.get(tk, "cut")
                if tv not in VALID_TRANSITIONS:
                    errors.append(f"shot '{sid}' invalid {tk}: {tv!r}")
            br = s.get("beat_ref")
            if br and known_beats and br not in known_beats:
                errors.append(f"shot '{sid}' references unknown beat_ref '{br}'")
            for mr in s.get("motif_refs") or []:
                if known_motifs and mr not in known_motifs:
                    errors.append(f"shot '{sid}' references unknown motif_ref '{mr}'")
        if cursor != fc:
            errors.append(f"incomplete frame coverage: ended at {cursor}, expected {fc}")
        for vl in doc.get("vo_lines") or []:
            if isinstance(vl, dict) and SSML_TAG_RE.search(str(vl.get("tagged_text", ""))):
                errors.append(f"vo_line '{vl.get('line_id')}' contains unsupported SSML markup")
        return _res(errors, advisories, {"frame_count": fc, "shot_count": len(shots), "shot_ids": [s.get("id") for s in shots if isinstance(s, dict)]})

    if stage == 4:  # score, VO & audio_grid.json
        am = doc.get("audio_mode", "hybrid")
        if am not in VALID_AUDIO_MODES:
            errors.append(f"score audio_mode must be one of {sorted(VALID_AUDIO_MODES)}")
        for tr in doc.get("tracks") or []:
            dur = tr.get("duration_seconds")
            if not _is_int(dur) or not (3 <= dur <= 300):
                errors.append(f"track '{tr.get('id')}' duration_seconds must be int in [3, 300]")
            if len(str(tr.get("prompt", "")).encode("utf-8")) > 4096:
                errors.append(f"track '{tr.get('id')}' prompt exceeds 4096 bytes")
        if doc.get("audio_grid") and not isinstance(doc["audio_grid"], dict):
            errors.append("audio_grid must be an object")
        return _res(errors, advisories, {"audio_mode": am, "track_count": len(doc.get("tracks") or []), "vo_count": len(doc.get("vo_lines") or [])})

    if stage == 5:  # build + dynamic assets
        g_cnt, e_cnt = _lint_assets_and_externals(doc, errors, advisories)
        sha = doc.get("html_sha256")
        if not sha or not SHA256_RE.match(str(sha)):
            errors.append("build requires 64-hex html_sha256")
        hb = doc.get("html_bytes")
        hard_mb = float(doc.get("hard_mb", 15.0))
        if not isinstance(hb, int) or hb <= 0:
            errors.append("build requires positive integer html_bytes")
        elif hb > int(hard_mb * 1024 * 1024):
            errors.append(f"html_bytes ({hb}) exceeds hard_mb ({hard_mb})")
        elif hb > int(float(doc.get("soft_mb", 5.0)) * 1024 * 1024):
            advisories.append(f"advisory: HTML size {hb / (1024*1024):.2f} MB exceeds soft budget.")
        vs = doc.get("verify_summary") or {}
        if not vs.get("pass"):
            errors.append("build verify_summary.pass must be true")
        if int(vs.get("outbound_network", 0)) != 0:
            errors.append("build detected outbound network request(s)")
        if vs.get("determinism_pass") is False:
            errors.append("build failed out-of-order seek(t) determinism probe")
        return _res(errors, advisories, {"html_bytes": hb, "html_sha256": sha, "generated_assets": g_cnt, "external_assets": e_cnt})

    if stage in (6, 7):  # 6 = look (Stage 6a), 7 = final edit (Stage 6b)
        g_cnt, e_cnt = _lint_assets_and_externals(doc, errors, advisories)
        if not doc.get("attached_bible") or not doc.get("attached_keyframes"):
            errors.append(f"stage {stage} ({STAGE_NAMES[stage]}) requires attached_bible=true AND attached_keyframes=true to prevent anchor drift")
        if not doc.get("keyframe_file_ids"):
            errors.append(f"stage {stage} must list Stage 5 keyframe_file_ids attached during critic review")
        if stage == 7:
            if not str(doc.get("director_statement") or "").strip():
                errors.append("final edit (stage 7) requires a one-paragraph director_statement")
            if not doc.get("edit_json_sha256") or not SHA256_RE.match(str(doc["edit_json_sha256"])):
                errors.append("final edit (stage 7) requires 64-hex edit_json_sha256")
            if not doc.get("html_sha256") or not SHA256_RE.match(str(doc["html_sha256"])):
                errors.append("final edit (stage 7) requires 64-hex html_sha256")
        return _res(errors, advisories, {"stage": stage, "generated_assets": g_cnt, "external_assets": e_cnt, "edit_revision": doc.get("edit_revision", 1)})

    return _res([], [], {"keys": sorted(doc.keys())})


class CinemaPromotionEngine:
    """Sole writer of Cinema Foundry `canon/`, `canon_versions` (for cinema-foundry), and `Site/`."""

    def __init__(
        self,
        zo_client: Any,
        *,
        database_id: str,
        workspace_id: str,
        owner_user_id: str,
        productions_folder_id: str,
        site_folder_id: str,
        site_films_folder_id: str,
        films_json_file_id: str | None = None,
    ):
        self.zo = zo_client
        self.db_id = database_id
        self.ws_id = workspace_id
        self.owner_user_id = owner_user_id
        self.productions_folder_id = productions_folder_id
        self.site_folder_id = site_folder_id
        self.site_films_folder_id = site_films_folder_id
        self.films_json_file_id = films_json_file_id

    def sql(self, query: str, params: list[Any] | None = None, *, read: bool = False) -> list[list[Any]]:
        params = params or []
        if read:
            res = self.zo.call("zo.database.query", {"database_id": self.db_id, "sql": query, "params": params, "max_rows": 4000})
        else:
            res = self.zo.call("zo.database.execute", {"database_id": self.db_id, "statements": [{"sql": query, "params": params}], "max_rows": 4000})
        if res.get("error"):
            raise RuntimeError(f"db_error: {res['error']}")
        return res["results"][0]["rows"]

    def _assert_cf_piece(self, piece_id: str) -> tuple[str, list[str], str | None, str, int]:
        rows = self.sql(
            "SELECT studio, pause_at, canon_folder_id, status, structure_reopens_used FROM render_studio.pieces WHERE id = $1",
            [piece_id],
            read=True,
        )
        if not rows:
            raise ValueError(f"piece not found: {piece_id}")
        studio = rows[0][0]
        if studio != STUDIO:
            raise PermissionError(f"cross-studio write refused: piece '{piece_id}' belongs to '{studio}', expected '{STUDIO}'")
        return studio, (_parse_json(rows[0][1]) or []), rows[0][2], rows[0][3], int(rows[0][4])

    def get_envelope(self) -> dict[str, int]:
        rows = self.sql(
            """SELECT max_gate_rounds, max_structure_reopens, concept_candidates, vo_takes_per_line,
                      default_duration_seconds, default_fps_num, default_fps_den, default_width, default_height
               FROM render_studio.studio_envelopes WHERE studio = $1""",
            [STUDIO],
            read=True,
        )
        if not rows:
            raise ValueError(f"missing studio_envelopes row for '{STUDIO}'")
        keys = (
            "max_gate_rounds", "max_structure_reopens", "concept_candidates", "vo_takes_per_line",
            "default_duration_seconds", "default_fps_num", "default_fps_den", "default_width", "default_height",
        )
        return dict(zip(keys, [int(x) for x in rows[0]]))

    def _check_round_bounds(self, round_num: int, env: dict[str, int]) -> None:
        if not _is_int(round_num) or round_num < 1 or round_num > env["max_gate_rounds"]:
            raise ValueError(f"round {round_num} outside envelope [1, {env['max_gate_rounds']}]; escalate or reopen instead")

    def _safe_kb_list(self, folder_id: str) -> list[dict[str, Any]]:
        try:
            return self.zo.call("zo.kb.list", {"folder_id": folder_id}).get("entries", [])
        except Exception as exc:
            if "resource_not_found" in str(exc).lower() or "permission_denied" in str(exc).lower():
                return []
            raise

    def _ensure_subfolder(self, parent_id: str, name: str) -> str:
        for e in self._safe_kb_list(parent_id):
            if e.get("kind") == "folder" and e["folder"]["name"] == name:
                return e["folder"]["id"]
        key = hashlib.sha256(f"cf-v2-sub:{parent_id}:{name}".encode()).hexdigest()[:32]
        created = self.zo.call("zo.folder.create", {"parent_folder_id": parent_id, "name": name, "idempotency_key": f"cfsub-{key}"})
        return created["id"]

    def _write_text_file(self, folder_id: str, name: str, text: str) -> dict[str, str]:
        for e in self._safe_kb_list(folder_id):
            if e.get("kind") == "file" and e["file"]["name"] == name:
                upd = self.zo.call("zo.file.update", {
                    "file_id": e["file"]["id"],
                    "expected_revision": e["file"]["revision"],
                    "content": text,
                })
                return {"file_id": upd["id"], "version_id": upd.get("current_version_id") or "", "path": e.get("path", name)}
        try:
            created = self.zo.call("zo.file.create", {"parent_folder_id": folder_id, "name": name, "content": text})
            return {"file_id": created["id"], "version_id": created.get("current_version_id") or created.get("version_id") or "", "path": created.get("path") or name}
        except Exception as exc:
            if "conflict" in str(exc).lower() or "exists" in str(exc).lower():
                stem, dot, ext = name.rpartition(".")
                alt = f"{stem}_{uuid.uuid4().hex[:6]}.{ext}" if dot else f"{name}_{uuid.uuid4().hex[:6]}"
                created = self.zo.call("zo.file.create", {"parent_folder_id": folder_id, "name": alt, "content": text})
                return {"file_id": created["id"], "version_id": created.get("current_version_id") or created.get("version_id") or "", "path": created.get("path") or alt}
            raise

    def _copy_file_to_folder(self, src_file_id: str, dst_folder_id: str, dst_name: str, content_type: str, *, existing_file_id: str | None = None) -> dict[str, Any]:
        """Download raw bytes via signed URL and create/update target file using prepare_create/prepare_update."""
        media_type = content_type.split(";", 1)[0].strip()
        rd = self.zo.call("zo.file.read", {"file_id": src_file_id, "format": "url"})
        with urllib.request.urlopen(rd["content"]["url"], timeout=120) as resp:
            raw = resp.read()
        sha = hashlib.sha256(raw).hexdigest()
        existing = None
        if existing_file_id:
            try:
                existing = self.zo.call("zo.file.get_metadata", {"file_id": existing_file_id})
            except Exception:
                existing = None
        if not existing:
            for e in self._safe_kb_list(dst_folder_id):
                if e.get("kind") == "file" and e["file"]["name"] == dst_name:
                    existing = e["file"]
                    break
        if existing:
            prep = self.zo.call("zo.file.prepare_update", {"file_id": existing["id"], "media_type": media_type, "byte_length": len(raw)})
            put_headers = dict(prep.get("upload_headers") or {"Content-Type": media_type})
            req = urllib.request.Request(prep["upload_url"], data=raw, method="PUT", headers=put_headers)
            with urllib.request.urlopen(req, timeout=120):
                pass
            done = self.zo.call("zo.file.update", {"file_id": existing["id"], "expected_revision": existing["revision"], "upload_id": prep["upload_id"]})
            return {"file_id": done["id"], "version_id": done.get("current_version_id") or "", "bytes": len(raw), "sha256": sha}
        prep = self.zo.call("zo.file.prepare_create", {"parent_folder_id": dst_folder_id, "name": dst_name, "media_type": media_type, "byte_length": len(raw)})
        put_headers = dict(prep.get("upload_headers") or {"Content-Type": media_type})
        req = urllib.request.Request(prep["upload_url"], data=raw, method="PUT", headers=put_headers)
        with urllib.request.urlopen(req, timeout=120):
            pass
        done = self.zo.call("zo.file.create", {"upload_id": prep["upload_id"]})
        return {"file_id": done["id"], "version_id": done.get("current_version_id") or done.get("version_id") or "", "bytes": len(raw), "sha256": sha}

    def get_active_canon(self, piece_id: str) -> dict[str, dict[str, Any]]:
        rows = self.sql(
            """SELECT id, canon_layer, stage, version_num, artifact_key, file_id, version_id, path, sha256, structured_lock, promoted_by
               FROM render_studio.active_canon_versions
               WHERE piece_id = $1 AND studio = $2
               ORDER BY stage ASC, version_num DESC""",
            [piece_id, STUDIO],
            read=True,
        )
        out: dict[str, dict[str, Any]] = {}
        for r in rows:
            if r[4] not in out:
                out[r[4]] = {
                    "id": r[0], "canon_layer": r[1], "stage": int(r[2]), "version_num": int(r[3]),
                    "artifact_key": r[4], "file_id": r[5], "version_id": r[6], "path": r[7],
                    "sha256": r[8], "structured_lock": _parse_json(r[9]) or {}, "promoted_by": r[10],
                }
        return out

    def init_piece(self, payload: dict[str, Any]) -> dict[str, Any]:
        env = self.get_envelope()
        piece_id = payload["piece_id"]
        slug = payload.get("slug") or piece_id
        title = payload["title"]
        brief_text = payload["brief_text"]
        dur = int(payload.get("duration_seconds", env["default_duration_seconds"]))
        if not (10 <= dur <= 600):
            raise ValueError("duration_seconds must be in [10, 600]")
        pause_at = list(payload.get("pause_at", []))
        bad = [p for p in pause_at if p not in VALID_PAUSE_STAGES]
        if bad:
            raise ValueError(f"invalid pause_at entries: {bad}")
        audio_mode = payload.get("audio_mode", "hybrid")
        if audio_mode not in VALID_AUDIO_MODES:
            raise ValueError(f"invalid audio_mode: {audio_mode}")

        drafts_id = payload.get("drafts_folder_id")
        canon_id = payload.get("canon_folder_id")
        if not payload.get("skip_folders"):
            root_id = self._ensure_subfolder(self.productions_folder_id, slug)
            drafts_id = drafts_id or self._ensure_subfolder(root_id, "drafts")
            canon_id = canon_id or self._ensure_subfolder(root_id, "canon")

        meta = dict(payload.get("metadata") or {})
        meta.setdefault("slug", slug)
        meta.setdefault("audio_mode", audio_mode)
        meta.setdefault("temperament", payload.get("temperament", "auto"))
        meta.setdefault("export_mp4", bool(payload.get("export_mp4", dur <= 120)))
        meta.setdefault("max_html_mb", payload.get("max_html_mb") or {"soft": 5.0, "hard": 15.0})

        self.sql(
            """INSERT INTO render_studio.pieces
               (id, studio, project_id, title, brief_text, duration_seconds, fps_num, fps_den, width, height, profile_tier, pause_at, current_stage, status, drafts_folder_id, canon_folder_id, metadata)
               VALUES ($1,$2,$3,$4,$5,$6,$7,1,1920,1080,'1080p',$8::jsonb,0,'active',$9,$10,$11::jsonb)
               ON CONFLICT (id) DO NOTHING""",
            [piece_id, STUDIO, slug, title, brief_text, dur, int(payload.get("fps", 24)), json.dumps(pause_at), drafts_id, canon_id, json.dumps(meta)],
        )
        return {"piece_id": piece_id, "studio": STUDIO, "slug": slug, "duration_seconds": dur, "pause_at": pause_at, "drafts_folder_id": drafts_id, "canon_folder_id": canon_id, "metadata": meta, "envelope": env}

    def record_stage_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        piece_id = payload["piece_id"]
        self._assert_cf_piece(piece_id)
        env = self.get_envelope()
        stage = int(payload["stage"])
        round_num = int(payload.get("round", 1))
        self._check_round_bounds(round_num, env)

        artifact = payload.get("artifact")
        lint = payload.get("lint_result")
        if artifact is not None and lint is None:
            canon_ctx = {k: v["structured_lock"] for k, v in self.get_active_canon(piece_id).items()}
            lint = run_cf_lint(stage, artifact, canon_ctx)
        lint = lint or {"passed": True, "errors": [], "advisories": [], "summary": {}}

        is_mech = bool(payload.get("mechanical_bounce")) or (not lint.get("passed", True))
        meta = dict(payload.get("metadata") or {})
        existing = self.sql(
            "SELECT metadata FROM render_studio.stage_runs WHERE piece_id=$1 AND stage=$2 AND round=$3",
            [piece_id, stage, round_num],
            read=True,
        )
        prev_meta = _parse_json(existing[0][0]) if existing else {}
        bounces = list((prev_meta or {}).get("mechanical_bounces") or [])
        if is_mech:
            bounces.append({"reason": payload.get("bounce_reason") or "lint_failed", "errors": lint.get("errors") or []})
        meta["mechanical_bounces"] = bounces
        meta["mechanical_bounce_count"] = len(bounces)

        status = "lint_failed" if is_mech else (payload.get("status") or "awaiting_review")
        run_id = payload.get("stage_run_id") or f"sr_{piece_id}_s{stage}_r{round_num}"
        stage_name = payload.get("stage_name") or STAGE_NAMES.get(stage, f"stage_{stage}")
        draft_sha = payload.get("draft_sha256") or (canonical_sha256(artifact) if artifact is not None else None)
        self.sql(
            """INSERT INTO render_studio.stage_runs
               (id, piece_id, studio, stage, stage_name, round, author_model, author_session_id,
                draft_file_id, draft_version_id, draft_path, draft_sha256, lint_passed, lint_result, advisory_flags, status, metadata)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14::jsonb,$15::jsonb,$16,$17::jsonb)
               ON CONFLICT (piece_id, stage, round) DO UPDATE SET
                author_model=EXCLUDED.author_model, author_session_id=EXCLUDED.author_session_id,
                draft_file_id=EXCLUDED.draft_file_id, draft_version_id=EXCLUDED.draft_version_id,
                draft_path=EXCLUDED.draft_path, draft_sha256=EXCLUDED.draft_sha256,
                lint_passed=EXCLUDED.lint_passed, lint_result=EXCLUDED.lint_result,
                advisory_flags=EXCLUDED.advisory_flags, status=EXCLUDED.status,
                metadata=EXCLUDED.metadata, updated_at=now()""",
            [
                run_id, piece_id, STUDIO, stage, stage_name, round_num,
                payload.get("author_model"), payload.get("author_session_id"),
                payload.get("draft_file_id"), payload.get("draft_version_id"), payload.get("draft_path"), draft_sha,
                not is_mech, json.dumps(lint), json.dumps(lint.get("advisories") or []),
                status, json.dumps(meta),
            ],
        )
        return {
            "stage_run_id": run_id, "stage": stage, "round": round_num,
            "consumed_creative_round": not is_mech,
            "mechanical_bounce_count": len(bounces),
            "status": status, "lint": lint, "draft_sha256": draft_sha,
        }

    def record_review(self, payload: dict[str, Any]) -> dict[str, Any]:
        piece_id = payload["piece_id"]
        _, _, _, piece_status, _ = self._assert_cf_piece(piece_id)
        env = self.get_envelope()
        stage = int(payload["stage"])
        round_num = int(payload.get("round", 1))
        # Consistent max_gate_rounds enforcement (fixes Render Studio v2 round-4 mismatch)
        self._check_round_bounds(round_num, env)

        verdict = payload["verdict"]
        if verdict not in ("approve", "revise", "escalate"):
            raise ValueError(f"invalid verdict: {verdict}")
        scores = validate_review_scores(payload.get("scores"))
        critic_role = payload["critic_role"]
        # Enforce anchor attachments & defect checklist on visual/final gates (stages 6 & 7)
        if stage in (6, 7) and critic_role == "visual_critic":
            if not payload.get("attached_bible") or not payload.get("attached_keyframes"):
                raise ValueError(f"stage {stage} visual_critic review must confirm attached_bible=true and attached_keyframes=true")
            checklist = payload.get("defect_checklist")
            if isinstance(checklist, dict):
                missing_ck = [k for k in DEFECT_KEYS if k not in checklist]
                if missing_ck:
                    raise ValueError(f"visual_critic defect_checklist missing keys: {missing_ck}")
            elif verdict == "approve":
                raise ValueError("visual_critic approve verdict on stage 6/7 requires defect_checklist dict covering all 6 HTML/WebGL checks")

        review_id = payload.get("review_id") or f"rev_{uuid.uuid4().hex[:16]}"
        saved = self.sql(
            """INSERT INTO render_studio.gate_reviews
               (id, piece_id, stage_run_id, studio, stage, round, critic_role, critic_model, critic_session_id,
                rubric_version, reviewed_file_id, reviewed_version_id, verdict, scores, weakest_elements, preserve_list, findings)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14::jsonb,$15::jsonb,$16::jsonb,$17::jsonb)
               ON CONFLICT (piece_id, stage, round, critic_role) DO UPDATE SET
                stage_run_id=EXCLUDED.stage_run_id, critic_model=EXCLUDED.critic_model,
                critic_session_id=EXCLUDED.critic_session_id, rubric_version=EXCLUDED.rubric_version,
                reviewed_file_id=EXCLUDED.reviewed_file_id, reviewed_version_id=EXCLUDED.reviewed_version_id,
                verdict=EXCLUDED.verdict, scores=EXCLUDED.scores,
                weakest_elements=EXCLUDED.weakest_elements, preserve_list=EXCLUDED.preserve_list,
                findings=EXCLUDED.findings, created_at=now()
               RETURNING id""",
            [
                review_id, piece_id, payload.get("stage_run_id"), STUDIO, stage, round_num,
                critic_role, payload["critic_model"], payload.get("critic_session_id"),
                payload["rubric_version"], payload.get("reviewed_file_id"), payload.get("reviewed_version_id"),
                verdict, json.dumps(scores), json.dumps(payload.get("weakest_elements") or []),
                json.dumps(payload.get("preserve_list") or []), json.dumps(payload.get("findings") or []),
            ],
        )
        if saved:
            review_id = saved[0][0]

        escalation_task_id = None
        if verdict == "escalate" or (verdict == "revise" and round_num >= env["max_gate_rounds"]):
            if not payload.get("skip_task") and piece_status != "escalated":
                escalation_task_id = self._open_task(
                    title=f"Cinema Foundry · {piece_id} stage {stage} ({STAGE_NAMES.get(stage, stage)}) needs review",
                    body=f"Piece `{piece_id}` paused at round {round_num}/{env['max_gate_rounds']} with verdict `{verdict}` from `{critic_role}` (`{payload['critic_model']}`).\n\nReview ID: `{review_id}`",
                )
            self.sql("UPDATE render_studio.pieces SET status='escalated', updated_at=now() WHERE id=$1", [piece_id])
        return {"review_id": review_id, "stage": stage, "round": round_num, "verdict": verdict, "escalation_task_id": escalation_task_id, "round_cap_reached": round_num >= env["max_gate_rounds"]}

    def promote(self, payload: dict[str, Any], *, promoted_by: str) -> dict[str, Any]:
        piece_id = payload["piece_id"]
        _, pause_at, canon_folder_id, _, _ = self._assert_cf_piece(piece_id)
        env = self.get_envelope()
        stage = int(payload["stage"])
        round_num = int(payload.get("round", 1))
        # Consistent max_gate_rounds enforcement (fixes Render Studio v2 round-4 mismatch)
        self._check_round_bounds(round_num, env)

        stage_name = STAGE_NAMES.get(stage, f"stage_{stage}")
        artifact_key = payload.get("artifact_key") or stage_name
        canon_layer = LAYER_TO_DB.get(payload.get("canon_layer") or STAGE_CANON_LAYER.get(stage, ""))
        if not canon_layer:
            raise ValueError(f"stage {stage} is not promotable")

        artifact = payload.get("artifact")
        if artifact is None and payload.get("draft_file_id"):
            rd = self.zo.call("zo.file.read", {"file_id": payload["draft_file_id"], "format": "text"})
            artifact = json.loads(rd["content"]["text"])
        if artifact is None:
            raise ValueError("promote requires artifact or draft_file_id")

        canon_ctx = {k: v["structured_lock"] for k, v in self.get_active_canon(piece_id).items()}
        lint = run_cf_lint(stage, artifact, canon_ctx)
        if not lint["passed"]:
            return {"promoted": False, "reason": "lint_failed", "lint": lint}

        human_signoff = payload.get("human_signoff")
        is_owner_escalation_override = (
            isinstance(human_signoff, dict)
            and human_signoff.get("approved") is True
            and human_signoff.get("escalation_override") is True
            and human_signoff.get("decided_by") == self.owner_user_id
            and bool(str(human_signoff.get("reason") or "").strip())
        )

        review_ids: list[str] = []
        if stage >= 1 and stage != 5:
            rev_rows = self.sql(
                """SELECT id, critic_role FROM render_studio.gate_reviews
                   WHERE piece_id=$1 AND stage=$2 AND round=$3 AND verdict='approve'""",
                [piece_id, stage, round_num],
                read=True,
            )
            roles = {r[1] for r in rev_rows}
            if stage in (6, 7):
                missing_roles = sorted({"visual_critic", "story_critic"} - roles)
                if missing_roles:
                    if is_owner_escalation_override and round_num >= env["max_gate_rounds"]:
                        all_rows = self.sql(
                            """SELECT id FROM render_studio.gate_reviews
                               WHERE piece_id=$1 AND stage=$2 AND round=$3""",
                            [piece_id, stage, round_num],
                            read=True,
                        )
                        review_ids = [r[0] for r in all_rows]
                    else:
                        return {"promoted": False, "reason": "missing_required_approving_reviews", "missing_roles": missing_roles, "stage": stage, "round": round_num}
                else:
                    review_ids = [r[0] for r in rev_rows]
            elif not rev_rows:
                if is_owner_escalation_override and round_num >= env["max_gate_rounds"]:
                    all_rows = self.sql(
                        """SELECT id FROM render_studio.gate_reviews
                           WHERE piece_id=$1 AND stage=$2 AND round=$3""",
                        [piece_id, stage, round_num],
                        read=True,
                    )
                    review_ids = [r[0] for r in all_rows]
                else:
                    return {"promoted": False, "reason": "missing_approving_review", "stage": stage, "round": round_num}
            else:
                review_ids = [r[0] for r in rev_rows]

        if stage_name in pause_at and not (isinstance(human_signoff, dict) and human_signoff.get("approved") is True):
            self.sql("UPDATE render_studio.pieces SET status='paused', updated_at=now() WHERE id=$1", [piece_id])
            return {"promoted": False, "reason": "awaiting_human_signoff", "pause_stage": stage_name}

        ver_rows = self.sql(
            "SELECT id, version_num FROM render_studio.canon_versions WHERE piece_id=$1 AND artifact_key=$2 ORDER BY version_num DESC LIMIT 1",
            [piece_id, artifact_key],
            read=True,
        )
        supersedes_id = ver_rows[0][0] if ver_rows else None
        next_ver = (int(ver_rows[0][1]) + 1) if ver_rows else 1
        digest = canonical_sha256(artifact)
        filename = payload.get("filename") or f"s{stage:02d}_{artifact_key}_v{next_ver}.json"
        target_folder = canon_folder_id or self._ensure_subfolder(self._ensure_subfolder(self.productions_folder_id, piece_id), "canon")
        written = self._write_text_file(target_folder, filename, json.dumps(artifact, indent=2, sort_keys=True))

        canon_id = f"cv_{piece_id}_{artifact_key}_v{next_ver}"
        structured_lock = payload.get("structured_lock") or lint.get("summary") or {}
        self.sql(
            """INSERT INTO render_studio.canon_versions
               (id, piece_id, studio, canon_layer, stage, version_num, artifact_key, file_id, version_id, path, sha256, structured_lock, promoted_by, gate_review_ids, human_signoff, supersedes_id)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12::jsonb,$13,$14::jsonb,$15::jsonb,$16)""",
            [
                canon_id, piece_id, STUDIO, canon_layer, stage, next_ver, artifact_key,
                written["file_id"], written["version_id"], written["path"], digest,
                json.dumps(structured_lock), promoted_by, json.dumps(review_ids),
                json.dumps(human_signoff) if human_signoff is not None else None,
                supersedes_id,
            ],
        )
        if stage in (5, 7):
            for ga in artifact.get("generated_assets") or []:
                kind = ga["kind"]
                if kind not in ("image", "texture", "matte", "video_plate"):
                    continue
                gid = f"ga_{hashlib.sha256((piece_id + ':' + ga['asset_id']).encode()).hexdigest()[:16]}"
                self.sql(
                    """INSERT INTO render_studio.generated_assets
                       (id, piece_id, asset_id, kind, bible_ref, shot_id, why_generated, consistency_plan, prompt, model, source_image_refs, file_id, version_id, sha256, byte_length, critic_review_id)
                       VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11::jsonb,$12,$13,$14,$15,$16)
                       ON CONFLICT (piece_id, asset_id) DO UPDATE SET
                        file_id=COALESCE(EXCLUDED.file_id, render_studio.generated_assets.file_id),
                        sha256=COALESCE(EXCLUDED.sha256, render_studio.generated_assets.sha256)""",
                    [
                        gid, piece_id, ga["asset_id"], kind, ga["bible_ref"], ga["shot_id"],
                        ga["why_generated"], ga["consistency_plan"], ga["prompt"], ga["model"],
                        json.dumps(ga.get("source_image_refs") or []),
                        ga.get("file_id"), ga.get("version_id"), ga.get("sha256"), ga.get("byte_length"),
                        review_ids[0] if review_ids else None,
                    ],
                )
        self.sql("UPDATE render_studio.stage_runs SET status='promoted', updated_at=now() WHERE piece_id=$1 AND stage=$2 AND round=$3", [piece_id, stage, round_num])
        self.sql("UPDATE render_studio.pieces SET current_stage=GREATEST(current_stage, $2), status='active', updated_at=now() WHERE id=$1", [piece_id, stage + 1])
        return {"promoted": True, "canon_version_id": canon_id, "canon_layer": canon_layer, "version_num": next_ver, "file_id": written["file_id"], "version_id": written["version_id"], "sha256": digest, "gate_review_ids": review_ids, "advisories": lint.get("advisories") or []}

    def publish_site(self, payload: dict[str, Any], *, promoted_by: str) -> dict[str, Any]:
        """Sole authorized writer of Site/films/ and Site/films.json (with expected_revision merge)."""
        piece_id = payload["piece_id"]
        _, pause_at, _, _, _ = self._assert_cf_piece(piece_id)
        active = self.get_active_canon(piece_id)
        if "edit" not in active:
            return {"published": False, "reason": "missing_promoted_final_edit_canon", "active_keys": sorted(active)}
        human_signoff = payload.get("human_signoff")
        if "publish" in pause_at and not (isinstance(human_signoff, dict) and human_signoff.get("approved") is True):
            self.sql("UPDATE render_studio.pieces SET status='paused', updated_at=now() WHERE id=$1", [piece_id])
            return {"published": False, "reason": "awaiting_human_signoff", "pause_stage": "publish"}

        slug = payload["slug"]
        html_file = self._copy_file_to_folder(payload["html_file_id"], self.site_films_folder_id, f"{slug}.html", "text/html; charset=utf-8")
        poster_info = None
        if payload.get("poster_file_id"):
            poster_info = self._copy_file_to_folder(payload["poster_file_id"], self.site_films_folder_id, f"{slug}-poster.png", "image/png")
        mp4_info = None
        if payload.get("mp4_file_id"):
            mp4_info = self._copy_file_to_folder(payload["mp4_file_id"], self.site_films_folder_id, f"{slug}.mp4", "video/mp4")

        # Merge into Site/films.json with optimistic concurrency (expected_revision), preserving existing films.
        films_entry = None
        if self.films_json_file_id:
            films_entry = self.zo.call("zo.file.get_metadata", {"file_id": self.films_json_file_id})
        if not films_entry:
            entries = self._safe_kb_list(self.site_folder_id)
            films_entry = next((e["file"] for e in entries if e.get("kind") == "file" and e["file"]["name"] == "films.json"), None)
        from datetime import datetime, timezone
        entry_meta = dict(payload.get("catalog_entry") or {})
        entry_meta.update({
            "slug": slug,
            "piece_id": piece_id,
            "title": payload.get("title") or entry_meta.get("title") or slug,
            "href": f"./films/{slug}.html",
            "file": f"films/{slug}.html",
            "html_file_id": html_file["file_id"],
            "html_bytes": html_file["bytes"],
            "size_kb": round(html_file["bytes"] / 1024.0, 1),
            "html_sha256": html_file["sha256"],
            "poster": f"./films/{slug}-poster.png" if poster_info else entry_meta.get("poster"),
            "poster_file_id": poster_info["file_id"] if poster_info else None,
            "mp4": f"./films/{slug}.mp4" if mp4_info else None,
            "mp4_file_id": mp4_info["file_id"] if mp4_info else None,
            "canon_edit_id": active["edit"]["id"],
            "runtime_version": "runtime-v4",
            "published_by": promoted_by,
            "created_at": entry_meta.get("created_at") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
        if films_entry:
            rd = self.zo.call("zo.file.read", {"file_id": films_entry["id"], "format": "text"})
            cur = json.loads(rd["content"]["text"])
            if isinstance(cur, dict) and isinstance(cur.get("films"), list):
                films_list = [f for f in cur["films"] if f.get("slug") != slug]
                films_list.insert(0, entry_meta)
                cur["films"] = films_list
                cur["updated_at"] = entry_meta["created_at"]
            elif isinstance(cur, list):
                cur = [entry_meta] + [f for f in cur if f.get("slug") != slug]
            else:
                cur = {"films": [entry_meta]}
            upd = self.zo.call("zo.file.update", {
                "file_id": films_entry["id"],
                "expected_revision": films_entry["revision"],
                "content": json.dumps(cur, indent=2) + "\n",
            })
            films_json_id = upd["id"]
            films_json_rev = upd.get("revision")
        else:
            cr = self.zo.call("zo.file.create", {
                "parent_folder_id": self.site_folder_id,
                "name": "films.json",
                "content": json.dumps({"films": [entry_meta]}, indent=2) + "\n",
            })
            films_json_id = cr["id"]
            films_json_rev = cr.get("revision")

        self.sql("UPDATE render_studio.pieces SET current_stage=8, status='completed', updated_at=now() WHERE id=$1", [piece_id])
        return {"published": True, "slug": slug, "html": html_file, "poster": poster_info, "mp4": mp4_info, "films_json_file_id": films_json_id, "films_json_revision": films_json_rev}

    def request_reopen(self, payload: dict[str, Any]) -> dict[str, Any]:
        piece_id = payload["piece_id"]
        _, _, _, _, used = self._assert_cf_piece(piece_id)
        env = self.get_envelope()
        target = payload["target_layer"]
        if target not in LAYER_ORDER:
            raise ValueError(f"invalid target_layer: {target}")
        if target == "structure" and used >= env["max_structure_reopens"]:
            return {"accepted": False, "reason": "structure_reopen_limit_exceeded", "used": used, "limit": env["max_structure_reopens"]}
        req_id = f"ro_{uuid.uuid4().hex[:16]}"
        owner_gated = target in ("core", "bible", "score")
        ev = dict(payload.get("evidence") or {})
        ev["cf_target_layer"] = target
        task_id = None
        if owner_gated:
            if not payload.get("skip_task"):
                task_id = self._open_task(f"Cinema Foundry reopen ({target}) · {piece_id}", f"Stage {payload.get('from_stage')} requested reopening `{target}` for `{piece_id}`.\n\nReason: {payload.get('reason')}")
            self.sql("UPDATE render_studio.pieces SET status='paused', updated_at=now() WHERE id=$1", [piece_id])
        self.sql(
            """INSERT INTO render_studio.reopen_requests
               (id, piece_id, studio, from_stage, target_layer, reason, evidence, status, escalation_task_id)
               VALUES ($1,$2,$3,$4,$5,$6,$7::jsonb,'pending',$8)""",
            [req_id, piece_id, STUDIO, int(payload["from_stage"]), LAYER_TO_DB[target], payload["reason"], json.dumps(ev), task_id],
        )
        if bool(payload.get("lead_approved")) and not owner_gated:
            return self.decide_reopen({"reopen_id": req_id, "approved": True, "decided_by": payload.get("decided_by") or "lead", "decision_note": "Lead-approved within envelope"})
        return {"accepted": True, "reopen_id": req_id, "status": "pending", "requires_human": owner_gated, "escalation_task_id": task_id}

    def decide_reopen(self, payload: dict[str, Any]) -> dict[str, Any]:
        req_id = payload["reopen_id"]
        approved = bool(payload["approved"])
        decided_by = payload["decided_by"]
        rows = self.sql("SELECT piece_id, studio, target_layer, status, evidence FROM render_studio.reopen_requests WHERE id=$1", [req_id], read=True)
        if not rows:
            raise ValueError(f"reopen not found: {req_id}")
        piece_id, studio, db_layer, status, raw_ev = rows[0]
        if studio != STUDIO:
            raise PermissionError(f"cross-studio reopen refused: {studio}")
        if status != "pending":
            raise ValueError(f"reopen already decided: {status}")
        ev = _parse_json(raw_ev) or {}
        cf_layer = ev.get("cf_target_layer") or db_layer
        if approved and cf_layer in ("core", "bible", "score") and decided_by != self.owner_user_id:
            return {"accepted": False, "reason": "owner_required_for_core_bible_or_score_reopen", "target_layer": cf_layer}

        invalidated: list[str] = []
        if approved:
            if cf_layer == "structure":
                env = self.get_envelope()
                upd = self.sql(
                    "UPDATE render_studio.pieces SET structure_reopens_used = structure_reopens_used + 1 WHERE id=$1 AND structure_reopens_used < $2 RETURNING structure_reopens_used",
                    [piece_id, env["max_structure_reopens"]],
                )
                if not upd:
                    return {"accepted": False, "reason": "structure_reopen_limit_exceeded", "limit": env["max_structure_reopens"]}
            cutoff_stage = LAYER_RESET_STAGE[cf_layer]
            for item in self.get_active_canon(piece_id).values():
                if item["stage"] >= cutoff_stage:
                    invalidated.append(item["id"])
                    self.sql("INSERT INTO render_studio.canon_invalidations(canon_version_id, reopen_request_id) VALUES($1,$2) ON CONFLICT DO NOTHING", [item["id"], req_id])
            self.sql("UPDATE render_studio.pieces SET current_stage=$2, status='active', updated_at=now() WHERE id=$1", [piece_id, cutoff_stage])

        new_status = "approved" if approved else "rejected"
        self.sql("UPDATE render_studio.reopen_requests SET status=$2, decided_by=$3, decision_note=$4, invalidated_canon_ids=$5::jsonb, decided_at=now() WHERE id=$1", [req_id, new_status, decided_by, payload.get("decision_note"), json.dumps(invalidated)])
        return {"accepted": True, "reopen_id": req_id, "status": new_status, "invalidated_canon_ids": invalidated}

    def record_usage(self, payload: dict[str, Any]) -> dict[str, Any]:
        uid = payload.get("id") or f"use_{uuid.uuid4().hex[:16]}"
        self.sql(
            """INSERT INTO render_studio.usage_ledger
               (id, piece_id, studio, stage, stage_name, kind, model_or_machine, agent_session_id,
                input_tokens, output_tokens, quantity, unit, estimated_usd, metadata)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14::jsonb)
               ON CONFLICT (id) DO NOTHING""",
            [
                uid, payload.get("piece_id"), STUDIO, payload.get("stage"), payload.get("stage_name"),
                payload["kind"], payload["model_or_machine"], payload.get("agent_session_id"),
                payload.get("input_tokens"), payload.get("output_tokens"), payload.get("quantity"),
                payload.get("unit"), payload.get("estimated_usd"), json.dumps(payload.get("metadata") or {}),
            ],
        )
        return {"usage_id": uid}

    def get_piece_state(self, piece_id: str) -> dict[str, Any]:
        self._assert_cf_piece(piece_id)
        rows = self.sql(
            "SELECT id, studio, project_id, title, duration_seconds, fps_num, pause_at, current_stage, status, structure_reopens_used, drafts_folder_id, canon_folder_id, metadata FROM render_studio.pieces WHERE id=$1",
            [piece_id],
            read=True,
        )
        r = rows[0]
        return {
            "piece": {
                "id": r[0], "studio": r[1], "slug": r[2], "title": r[3], "duration_seconds": int(r[4]),
                "fps": int(r[5]), "pause_at": _parse_json(r[6]) or [], "current_stage": int(r[7]),
                "status": r[8], "structure_reopens_used": int(r[9]), "drafts_folder_id": r[10],
                "canon_folder_id": r[11], "metadata": _parse_json(r[12]) or {},
            },
            "envelope": self.get_envelope(),
            "active_canon": self.get_active_canon(piece_id),
        }

    def _open_task(self, title: str, body: str) -> str | None:
        try:
            c = self.zo.call("zo.task.create", {
                "workspace_id": self.ws_id, "title": title[:200], "body": body,
                "assignee": {"type": "user", "id": self.owner_user_id},
            })
            return c.get("id")
        except Exception:
            return None

    def handle(self, operation: str, payload: dict[str, Any], *, promoted_by: str) -> dict[str, Any]:
        ops = {
            "init_piece": lambda p: self.init_piece(p),
            "record_stage_run": lambda p: self.record_stage_run(p),
            "record_review": lambda p: self.record_review(p),
            "promote": lambda p: self.promote(p, promoted_by=promoted_by),
            "publish_site": lambda p: self.publish_site(p, promoted_by=promoted_by),
            "request_reopen": lambda p: self.request_reopen(p),
            "decide_reopen": lambda p: self.decide_reopen(p),
            "record_usage": lambda p: self.record_usage(p),
            "get_piece_state": lambda p: self.get_piece_state(p["piece_id"]),
            "lint": lambda p: run_cf_lint(int(p["stage"]), p["artifact"], {k: v["structured_lock"] for k, v in self.get_active_canon(p["piece_id"]).items()} if p.get("piece_id") else {}),
        }
        if operation not in ops:
            raise ValueError(f"unsupported promotion operation: {operation}")
        return ops[operation](payload)
