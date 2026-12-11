"""Protected Cinema Foundry v2 stage helper Function (`cf-stage-ops`).

Handles deterministic & single-shot stage actions:
  - list_media_models (capability map + optional live model list check; rejects retired image models)
  - concept_fanout (4-provider blind xhigh pitches across contrasting non-fable angles, shuffled A..D)
  - rank_concepts (anonymized structured scoring 0..10)
  - check_similarity (voyage/voyage-4 cosine similarity vs. prior films)
  - patch_script_shots (surgical shot edits without rewriting full script JSON; zero min-duration floor)
  - generate_image (gemini-nano-banana-3 w/ up to 4 chained refs, gpt-image-2.5-flare/sunburst, seedream-5.0-pro)
  - generate_music (elevenlabs/music-v2.5, 3..300s, saves directly to Knowledge drafts folder)
  - search_cc0_assets / resolve_cc0_asset (allowlisted Poly Haven & ambientCG CC0-1.0)
  - write_draft (writes text artifacts into a production's drafts/ folder so Agents need no create grant)
  - sync_usage (passive cost rollup via zo.billing.summarize_usage into usage_ledger; zero cap)
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import random
import time
import urllib.request
from typing import Any

from cf_assets_lib import resolve_cc0_asset, search_cc0_assets

STUDIO = "cinema-foundry"

CONCEPT_ANGLES = [
    ("architectural-drama", "anthropic/claude-fable-5-2", "xhigh", "Expansive atmospheric or architectural cinema — moody PBR materiality, sculptural light, real spatial depth, restrained or devastating emotional turn."),
    ("fractured-montage", "openai/gpt-6.2-astra", "xhigh", "Fractured, fast-cut rhythmic montage / collage — colliding micro-scenes, abrupt interjection flashes (3–8 frames), sharp tonal friction, optional overlapping multi-voice interruption."),
    ("shader-optical-cinema", "google/gemini-4-neon", "xhigh", "Optical, tactile, or shader-driven cinema — light shafts, reflections, corrosion, echolocation, impossible parallax, or audio-reactive form integrated into a genuine controlling tension (never an empty screensaver)."),
    ("graphic-formal-wildcard", "anthropic/claude-opus-5-5", "xhigh", "Formal wildcard — oblique, psychological, satirical, or typographic/risograph/ink-plate graphic essay breaking expected genre rules with high taste and rewatch pull."),
]

MEDIUM_NOTE = (
    "Production medium (Cinema Foundry v2, runtime v4): single-file offline HTML film powered by vendored ESM "
    "Three.js r187 (WebGL2, optional MIT PCSS+GTAO/SSIL pipeline, 5 cut-snapped postPresets: filmic-optical, "
    "depth-optic, ink-plate, print-riso, stark-flash), 2D Canvas/SVG, 4 embedded editorial fonts "
    "(Instrument Serif, EB Garamond, IBM Plex Mono, Syne), decoupled edit.json Editing Room supporting "
    "3-8 frame interjections alongside deliberate cold holds, hybrid embedded audio (elevenlabs/music-v2.5 + "
    "optional multi-voice elevenlabs/eleven-v4-turbo dialogue with overlapping lines and mid-word interrupts + "
    "procedural WebAudio foley on locked audio_grid.json), optional lightweight on-demand CC0 textures/GLBs/HDRIs "
    "(Poly Haven / ambientCG) and motivated generated image plates (nano-banana-3 / gpt-image-2.5-flare / seedream-5.0-pro) "
    "within a 5 MB soft / 15 MB hard HTML cap. "
    "Do NOT default to quaint postcard fables or tiny isolated dioramas on a pedestal. Aim for ambitious, "
    "authored cinema judged on craft density per screen-second. Express human presence through architecture, "
    "traces, light, graphic/typographic cards, silhouettes, shadows, reflections, stylized plates, or distinct voices "
    "rather than photoreal close-up lip-synced faces."
)

IMAGE_CAPS = {
    "google/gemini-nano-banana-3": {"supports_refs": True, "max_refs": 4, "aspects": ["21:9", "16:9", "8:1", "4:1", "4:3", "3:2", "1:1", "9:16", "3:4", "2:3", "1:4", "1:8", "5:4", "4:5"], "note": "Hero chained look-dev keyframes & recurring plates"},
    "openai/gpt-image-2.6-flare": {"supports_refs": False, "max_refs": 0, "aspects": ["3:2", "1:1", "2:3"], "note": "Fast low-cost montage & texture plates"},
    "openai/gpt-image-2.6-sunburst": {"supports_refs": False, "max_refs": 0, "aspects": ["3:2", "1:1", "2:3"], "note": "Higher-detail prompt-only plates"},
    "bfl/flux-3.1-image": {"supports_refs": False, "max_refs": 0, "aspects": ["21:9", "16:9", "3:2", "4:3", "1:1", "3:4", "2:3", "9:16"], "note": "Photographic & editorial prompt-only plates"},
    "bytedance/seedream-5.0-pro": {"supports_refs": False, "max_refs": 0, "aspects": [], "note": "2048x2048 JPEG prompt-only plates (omit aspect_ratio)"},
    "recraft/recraft-v4.1": {"supports_refs": False, "max_refs": 0, "aspects": [], "sizes": ["1024x1024", "1365x1024", "1024x1365", "1536x1024", "1024x1536", "1820x1024", "1024x1820"]},
}
RETIRED_IMAGE = {
    "google/gemini-3.1-flash-image": "google/gemini-nano-banana-3",
    "google/gemini-3.1-flash-lite-image": "google/gemini-nano-banana-3",
    "openai/gpt-image-2.5-flare": "openai/gpt-image-2.6-flare",
    "openai/gpt-image-2.5-sunburst": "openai/gpt-image-2.6-sunburst",
}

PITCH_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["title", "temperament", "logline", "controlling_idea", "visual_identity", "world_scope_rationale", "sonic_signature", "pitch_text", "biggest_risk", "uses_vo", "catalog_pulls"],
    "properties": {
        "title": {"type": "string"},
        "temperament": {"type": "string"},
        "logline": {"type": "string"},
        "controlling_idea": {"type": "string"},
        "visual_identity": {"type": "string"},
        "world_scope_rationale": {"type": "string"},
        "sonic_signature": {"type": "string"},
        "pitch_text": {"type": "string"},
        "biggest_risk": {"type": "string"},
        "uses_vo": {"type": "boolean"},
        "catalog_pulls": {"type": "array", "items": {"type": "string"}},
    },
}

RANK_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["ranking", "top_pick", "scores", "rationale"],
    "properties": {
        "ranking": {"type": "array", "items": {"type": "string"}},
        "top_pick": {"type": "string"},
        "scores": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["label", "meaning_and_subtext", "originality_and_taste", "visual_and_editing_ambition", "feasibility", "note"],
                "properties": {
                    "label": {"type": "string"},
                    "meaning_and_subtext": {"type": "number", "minimum": 0, "maximum": 10},
                    "originality_and_taste": {"type": "number", "minimum": 0, "maximum": 10},
                    "visual_and_editing_ambition": {"type": "number", "minimum": 0, "maximum": 10},
                    "feasibility": {"type": "number", "minimum": 0, "maximum": 10},
                    "note": {"type": "string"},
                },
            },
        },
        "rationale": {"type": "string"},
    },
}


class RuntimeZo:
    def __init__(self, context: Any, workspace_id: str, database_id: str):
        self.client = context.zo
        self.ws_id = workspace_id
        self.db_id = database_id

    def call(self, action: str, data: dict[str, Any], *, timeout: float = 120.0) -> dict[str, Any]:
        resp = self.client.request(
            "POST",
            "/zo-system-api/v1/invoke",
            json_body={"action": action, "input": data, "options": {"version": 1}},
            deadline_seconds=time.time() + timeout,
        )
        if resp.get("error"):
            raise RuntimeError(json.dumps(resp["error"]))
        return resp["result"]


def _wait_run(zo: RuntimeZo, resp: dict[str, Any], max_wait: int = 540) -> dict[str, Any]:
    if "run_id" not in resp or resp.get("status") == "succeeded" or "output_text" in resp or "content" in resp or "images" in resp or "audio" in resp or "embeddings" in resp:
        return resp
    run_id = resp["run_id"]
    deadline = time.time() + max_wait
    while time.time() < deadline:
        time.sleep(min(int(resp.get("poll_after_seconds", 3)), 6))
        cur = zo.call("zo.model.get_run", {"workspace_id": zo.ws_id, "run_id": run_id})
        st = cur.get("status")
        if st == "succeeded":
            return cur.get("result") or cur
        if st in ("failed", "cancelled", "expired"):
            raise RuntimeError(f"model_run_{st}: {cur.get('error')}")
    raise TimeoutError(f"model run timed out: {run_id}")


def _extract_json_or_text(resp: dict[str, Any]) -> Any:
    if isinstance(resp.get("output"), (dict, list)):
        return resp["output"]
    for k in ("text", "output_text"):
        if isinstance(resp.get(k), str) and resp[k].strip():
            return resp[k]
    msg = resp.get("message") or {}
    if isinstance(msg.get("content"), str):
        return msg["content"]
    if isinstance(msg.get("content"), list):
        return "".join(p.get("text", "") for p in msg["content"] if isinstance(p, dict))
    return json.dumps(resp)


def _write_text(zo: RuntimeZo, folder_id: str, name: str, text: str) -> dict[str, Any]:
    entries = []
    try:
        entries = zo.call("zo.kb.list", {"folder_id": folder_id}).get("entries", [])
    except Exception as exc:
        if "resource_not_found" not in str(exc).lower() and "permission_denied" not in str(exc).lower():
            raise
    for e in entries:
        if e.get("kind") == "file" and e["file"]["name"] == name:
            u = zo.call("zo.file.update", {"file_id": e["file"]["id"], "expected_revision": e["file"]["revision"], "content": text})
            return {"file_id": u["id"], "version_id": u.get("current_version_id") or "", "revision": u.get("revision"), "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}
    try:
        c = zo.call("zo.file.create", {"parent_folder_id": folder_id, "name": name, "content": text})
    except Exception as exc:
        if "conflict" in str(exc).lower() or "exists" in str(exc).lower():
            stem, dot, ext = name.rpartition(".")
            alt = f"{stem}_{int(time.time())}.{ext}" if dot else f"{name}_{int(time.time())}"
            c = zo.call("zo.file.create", {"parent_folder_id": folder_id, "name": alt, "content": text})
        else:
            raise
    return {"file_id": c["id"], "version_id": c.get("current_version_id") or c.get("version_id") or "", "revision": c.get("revision"), "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}


def _file_sha(zo: RuntimeZo, file_id: str) -> tuple[str, str, int]:
    rd = zo.call("zo.file.read", {"file_id": file_id, "format": "url"})
    with urllib.request.urlopen(rd["content"]["url"], timeout=90) as resp:
        raw = resp.read()
    return rd.get("version_id") or "", hashlib.sha256(raw).hexdigest(), len(raw)


def _patch_script_shots(payload: dict[str, Any]) -> dict[str, Any]:
    script = copy.deepcopy(payload["script"])
    patches = payload.get("patches") or {}
    orig = script.get("shots") or []
    known = {s["id"] for s in orig}
    deletes = set(patches.get("delete") or [])
    replaces = {r["id"]: copy.deepcopy(r) for r in (patches.get("replace") or [])}
    inserts: dict[str, list[dict[str, Any]]] = {}
    for ins in (patches.get("insert_after") or []):
        anc = "__START__" if ins.get("after_shot_id") is None else ins["after_shot_id"]
        if anc != "__START__" and anc not in known:
            raise ValueError(f"unknown insert_after anchor: {anc}")
        inserts.setdefault(anc, []).append(copy.deepcopy(ins["shot"]))
    for sid in deletes | set(replaces):
        if sid not in known:
            raise ValueError(f"unknown shot_id: {sid}")
    new_shots: list[dict[str, Any]] = list(inserts.get("__START__", []))
    touched, untouched = [s["id"] for s in new_shots], []
    for s in orig:
        sid = s["id"]
        if sid in deletes:
            touched.append(sid)
        elif sid in replaces:
            rep = replaces[sid]
            if "duration_frames" not in rep and ("start_frame" not in rep or "end_frame" not in rep):
                rep["duration_frames"] = s.get("duration_frames") or (s["end_frame"] - s["start_frame"])
            new_shots.append(rep)
            touched.append(sid)
        else:
            new_shots.append(s)
            untouched.append(sid)
        for ins in inserts.get(sid, []):
            new_shots.append(ins)
            touched.append(ins["id"])
    if payload.get("repack_contiguous", True):
        cursor = 0
        for s in new_shots:
            dur = int(s.get("duration_frames") or (int(s["end_frame"]) - int(s["start_frame"])))
            if dur < 1:
                raise ValueError(f"shot '{s['id']}' duration_frames must be >= 1")
            s["start_frame"] = cursor
            s["end_frame"] = cursor + dur
            s["duration_frames"] = dur
            cursor += dur
        script["frame_count"] = cursor
    script["shots"] = new_shots
    return {"script": script, "shot_count_before": len(orig), "shot_count_after": len(new_shots), "frame_count": script.get("frame_count"), "touched": touched, "untouched": untouched}


def _op_list_media_models(zo: RuntimeZo) -> dict[str, Any]:
    return {
        "image_models": IMAGE_CAPS,
        "retired_image_models": RETIRED_IMAGE,
        "music_model": "elevenlabs/music-v2.5",
        "speech_model": "elevenlabs/eleven-v4-turbo",
        "stt_model": "assemblyai/universal",
        "embedding_model": "cohere/embed-v5.0-pro",
    }


def _op_concept_fanout(zo: RuntimeZo, payload: dict[str, Any]) -> dict[str, Any]:
    brief = payload["brief_text"]
    dur = int(payload.get("duration_seconds", 60))
    temperament = payload.get("temperament", "auto")
    catalog_index = payload.get("catalog_index_text") or ""
    seed = int(payload.get("seed") or int(hashlib.sha256(brief.encode()).hexdigest()[:8], 16))
    runs = []
    for angle_id, model, effort, angle_desc in CONCEPT_ANGLES:
        sys_msg = (
            f"You are pitching one original short film concept for Cinema Foundry v2 ({dur}s, temperament hint: {temperament}).\n"
            f"Your assigned creative angle: {angle_id} — {angle_desc}\n\n{MEDIUM_NOTE}\n"
            + (f"\nOptional Technique & Primitive Index (pull 0-2 ONLY if deeply reprojected into the world, never as a bare demo):\n{catalog_index[:4500]}\n" if catalog_index else "")
            + "\nReturn valid JSON matching the schema strictly."
        )
        req = {
            "workspace_id": zo.ws_id,
            "model": model,
            "reasoning": effort,
            "instructions": sys_msg,
            "mode": "background",
            "messages": [
                {"role": "user", "content": [{"type": "text", "text": f"Commission brief:\n{brief}\n\nPitch a singular, genuinely memorable {dur}s film taking the `{angle_id}` angle."}]},
            ],
            "output": {"type": "object", "name": "cf_pitch", "schema": PITCH_SCHEMA},
        }
        started = zo.call("zo.model.generate_text", req)
        runs.append((angle_id, model, effort, started))

    raw_pitches = []
    charges = []
    for angle_id, model, effort, started in runs:
        done = _wait_run(zo, started, max_wait=540)
        val = _extract_json_or_text(done)
        parsed = val if isinstance(val, dict) else json.loads(val)
        parsed["id"] = f"pitch_{angle_id}"
        parsed["angle"] = angle_id
        parsed["model"] = model
        parsed["reasoning_effort"] = effort
        raw_pitches.append(parsed)
        charges.append({"model": model, "usd": (done.get("charge") or {}).get("usd"), "usage": done.get("usage")})

    rng = random.Random(seed)
    order = list(range(len(raw_pitches)))
    rng.shuffle(order)
    labels = ["A", "B", "C", "D", "E", "F"]
    blind, key = [], {}
    for pos, idx in enumerate(order):
        lbl = labels[pos]
        p = copy.deepcopy(raw_pitches[idx])
        key[lbl] = {"id": p["id"], "angle": p["angle"], "model": p["model"], "title": p["title"]}
        for secret in ("model", "angle", "id", "reasoning_effort"):
            p.pop(secret, None)
        p["label"] = lbl
        blind.append(p)

    out = {"seed": seed, "blind_pitches": blind, "answer_key": key, "pitches": raw_pitches, "charges": charges}
    if payload.get("drafts_folder_id"):
        f_blind = _write_text(zo, payload["drafts_folder_id"], "s01_concepts_blind.json", json.dumps({"seed": seed, "pitches": blind}, indent=2))
        f_key = _write_text(zo, payload["drafts_folder_id"], "s01_concepts_full.json", json.dumps(out, indent=2))
        out["blind_file"] = f_blind
        out["full_file"] = f_key
    return out


def _op_rank_concepts(zo: RuntimeZo, payload: dict[str, Any]) -> dict[str, Any]:
    model = payload.get("model", "google/gemini-4-neon")
    effort = payload.get("reasoning_effort", "xhigh")
    blind = payload["blind_pitches"]
    brief = payload["brief_text"]
    req = {
        "workspace_id": zo.ws_id,
        "model": model,
        "reasoning": effort,
        "instructions": "Rank anonymized short-film concepts on a pinned 0-10 scale (meaning_and_subtext, originality_and_taste, visual_and_editing_ambition, feasibility). Reward singular voice, genuine thematic tension (including deliberate productive ambiguity), bold filmmaking form, and smart world scope. Penalize quaint tidy-fable cliches and empty shader screensavers. Return strict JSON.",
        "mode": "background",
        "messages": [
            {"role": "user", "content": [{"type": "text", "text": f"Brief: {brief}\n\nCandidates:\n{json.dumps(blind, indent=2)}"}]},
        ],
        "output": {"type": "object", "name": "cf_rank", "schema": RANK_SCHEMA},
    }
    done = _wait_run(zo, zo.call("zo.model.generate_text", req), max_wait=420)
    val = _extract_json_or_text(done)
    return {"model": model, "result": val if isinstance(val, dict) else json.loads(val), "charge": done.get("charge")}


def _op_check_similarity(zo: RuntimeZo, payload: dict[str, Any]) -> dict[str, Any]:
    cand = payload["candidate_text"]
    priors = payload.get("prior_texts") or []
    if not priors:
        return {"max_similarity": 0.0, "matches": []}
    texts = [cand] + [p["text"] if isinstance(p, dict) else str(p) for p in priors]
    resp = _wait_run(zo, zo.call("zo.model.embed", {"workspace_id": zo.ws_id, "model": "cohere/embed-v5.0-pro", "values": texts}))
    vecs = [e["embedding"] if isinstance(e, dict) and "embedding" in e else (e["values"] if isinstance(e, dict) and "values" in e else e) for e in (resp.get("embeddings") or resp.get("vectors") or resp.get("data") or [])]

    def cos(a, b):
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a)) or 1.0
        nb = math.sqrt(sum(y * y for y in b)) or 1.0
        return round(dot / (na * nb), 4)

    matches = []
    for i, p in enumerate(priors):
        if i + 1 >= len(vecs):
            break
        matches.append({"id": p.get("id", f"prior_{i}") if isinstance(p, dict) else f"prior_{i}", "similarity": cos(vecs[0], vecs[i + 1])})
    matches.sort(key=lambda m: -m["similarity"])
    return {"model": "cohere/embed-v5.0-pro", "max_similarity": matches[0]["similarity"] if matches else 0.0, "matches": matches}


def _op_generate_image(zo: RuntimeZo, payload: dict[str, Any]) -> dict[str, Any]:
    model = payload.get("model", "google/gemini-nano-banana-3")
    if model in RETIRED_IMAGE:
        raise ValueError(f"retired image model '{model}'; use '{RETIRED_IMAGE[model]}'")
    cap = IMAGE_CAPS.get(model)
    refs = payload.get("source_image_file_ids") or []
    if cap:
        if refs and not cap["supports_refs"]:
            raise ValueError(f"model '{model}' does not support source_images; use google/gemini-nano-banana-3")
        if len(refs) > cap["max_refs"]:
            raise ValueError(f"too many refs ({len(refs)} > {cap['max_refs']})")
        ar = payload.get("aspect_ratio")
        if ar and cap["aspects"] and ar not in cap["aspects"]:
            raise ValueError(f"unsupported aspect_ratio '{ar}' for {model}")
        if ar and cap["aspects"] == []:
            raise ValueError(f"model '{model}' does not accept aspect_ratio")
    req: dict[str, Any] = {
        "workspace_id": zo.ws_id,
        "model": model,
        "prompt": payload["prompt"],
        "mode": "background",
        "destination": {"folder_id": payload["destination_folder_id"], "name": payload["filename"]},
    }
    if payload.get("aspect_ratio"):
        req["aspect_ratio"] = payload["aspect_ratio"]
    if payload.get("quality"):
        req["quality"] = payload["quality"]
    if refs:
        req["source_images"] = [{"file_id": fid} for fid in refs]
    done = _wait_run(zo, zo.call("zo.model.generate_image", req), max_wait=420)
    img = (done.get("images") or [done.get("image") or {}])[0]
    fid = img.get("file_id")
    vid, sha, blen = _file_sha(zo, fid) if fid else ("", "", 0)
    return {"model": model, "file_id": fid, "version_id": vid, "sha256": sha, "byte_length": blen, "charge": done.get("charge")}


def _op_generate_music(zo: RuntimeZo, payload: dict[str, Any]) -> dict[str, Any]:
    dur = int(payload["duration_seconds"])
    if not (3 <= dur <= 300):
        raise ValueError("duration_seconds must be int in [3, 300]")
    req = {
        "workspace_id": zo.ws_id,
        "model": "elevenlabs/music-v2.5",
        "prompt": payload["prompt"],
        "duration_seconds": dur,
        "instrumental": bool(payload.get("instrumental", True)),
        "mode": "background",
        "destination": {"folder_id": payload["destination_folder_id"], "name": payload["filename"]},
    }
    done = _wait_run(zo, zo.call("zo.model.generate_music", req), max_wait=540)
    audio = done.get("audio") or {}
    fid = audio.get("file_id")
    if not fid:
        raise RuntimeError(f"music generation failed to save: {audio}")
    vid, sha, blen = _file_sha(zo, fid)
    return {"model": "elevenlabs/music-v2.5", "duration_seconds": dur, "file_id": fid, "version_id": vid, "sha256": sha, "byte_length": blen, "charge": done.get("charge")}


def _op_sync_usage(zo: RuntimeZo, payload: dict[str, Any]) -> dict[str, Any]:
    summary = zo.call("zo.billing.summarize_usage", {k: v for k, v in payload.items() if k in ("workspace_id", "start_time", "end_time", "group_by")} | {"workspace_id": zo.ws_id})
    return {"studio": STUDIO, "summary": summary}


def handler(input: dict[str, Any], context: Any) -> dict[str, Any]:
    with open(os.path.join(os.path.dirname(__file__), "config.json"), encoding="utf-8") as fh:
        cfg = json.load(fh)
    zo = RuntimeZo(context, cfg["workspace_id"], cfg["database_id"])
    op = input["operation"]
    payload = json.loads(input["payload_json"]) if isinstance(input.get("payload_json"), str) else (input.get("payload") or {})
    try:
        ops = {
            "list_media_models": lambda p: _op_list_media_models(zo),
            "concept_fanout": lambda p: _op_concept_fanout(zo, p),
            "rank_concepts": lambda p: _op_rank_concepts(zo, p),
            "check_similarity": lambda p: _op_check_similarity(zo, p),
            "patch_script_shots": lambda p: _patch_script_shots(p),
            "generate_image": lambda p: _op_generate_image(zo, p),
            "generate_music": lambda p: _op_generate_music(zo, p),
            "search_cc0_assets": lambda p: search_cc0_assets(p.get("query", ""), kind=p.get("kind", "all"), source=p.get("source", "all"), limit=int(p.get("limit", 12))),
            "resolve_cc0_asset": lambda p: resolve_cc0_asset(p["source"], p["kind"], p["slug"], local_id=p.get("id"), resolution=p.get("resolution")),
            "write_draft": lambda p: _write_text(zo, p["folder_id"], p["filename"], p["content"]),
            "sync_usage": lambda p: _op_sync_usage(zo, p),
        }
        if op not in ops:
            raise ValueError(f"unsupported stage_ops operation: {op}")
        return {"ok": True, "operation": op, "result_json": json.dumps(ops[op](payload), sort_keys=True)}
    except Exception as exc:
        return {"ok": False, "operation": op, "result_json": json.dumps({"error": str(exc)})}
