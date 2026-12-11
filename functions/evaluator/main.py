"""Protected Cinema Foundry v2 Holdout Evaluator Function (`cf-evaluator`).

Sole non-owner reader of protected `/workspace/Cinema Foundry/Holdouts/`.
Runs paired blind A/B trials gating edits to `CRAFT_PLAYBOOK.md`, `taste-and-grammar.md`,
and skill files, logging outcomes in `render_studio.eval_runs` (`studio='cinema-foundry'`).
Never leaks holdout brief contents back to non-owner callers in responses.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import time
import uuid
from typing import Any

STUDIO = "cinema-foundry"

JUDGE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["winner", "score_a", "score_b", "reason"],
    "properties": {
        "winner": {"type": "string", "enum": ["A", "B", "tie"]},
        "score_a": {"type": "number", "minimum": 0, "maximum": 10},
        "score_b": {"type": "number", "minimum": 0, "maximum": 10},
        "reason": {"type": "string"},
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


def _gen(zo: RuntimeZo, model: str, system: str, user: str, effort: str = "high", schema: dict[str, Any] | None = None) -> str:
    req: dict[str, Any] = {
        "workspace_id": zo.ws_id, "model": model, "reasoning": effort,
        "instructions": system, "mode": "background",
        "messages": [{"role": "user", "content": [{"type": "text", "text": user}]}],
    }
    if schema:
        req["output"] = {"type": "object", "name": "cf_eval", "schema": schema}
    cur = zo.call("zo.model.generate_text", req)
    deadline = time.time() + 420
    while "run_id" in cur and cur.get("status") not in ("succeeded", None) and "text" not in cur and "output" not in cur:
        if time.time() > deadline:
            raise TimeoutError("eval model timed out")
        time.sleep(3)
        cur = zo.call("zo.model.get_run", {"workspace_id": zo.ws_id, "run_id": cur["run_id"]})
        if cur.get("status") == "succeeded":
            cur = cur.get("result") or cur
            break
        if cur.get("status") in ("failed", "cancelled", "expired"):
            raise RuntimeError(f"eval model failed: {cur.get('error')}")
    if isinstance(cur.get("output"), (dict, list)):
        return json.dumps(cur["output"])
    for k in ("text", "output_text"):
        if isinstance(cur.get(k), str):
            return cur[k]
    c = (cur.get("message") or {}).get("content", "")
    return c if isinstance(c, str) else "".join(x.get("text", "") for x in c if isinstance(x, dict))


def handler(input: dict[str, Any], context: Any) -> dict[str, Any]:
    with open(os.path.join(os.path.dirname(__file__), "config.json"), encoding="utf-8") as fh:
        cfg = json.load(fh)
    zo = RuntimeZo(context, cfg["workspace_id"], cfg["database_id"])
    op = input.get("operation", "inventory")
    p = json.loads(input["payload_json"]) if isinstance(input.get("payload_json"), str) else (input.get("payload") or {})
    try:
        configured_ids = cfg.get("holdout_file_ids")
        if isinstance(configured_ids, list) and configured_ids:
            files = []
            for fid in configured_ids:
                meta = zo.call("zo.file.get_metadata", {"file_id": fid})
                files.append({"id": meta.get("id", fid), "name": meta.get("name", fid)})
        else:
            listed = zo.call("zo.kb.list", {"folder_id": cfg["holdouts_folder_id"]})
            files = sorted([e["file"] for e in listed.get("entries", []) if e.get("kind") == "file" and e["file"]["name"].endswith((".md", ".json"))], key=lambda x: x["name"])
        if op == "inventory":
            return {"ok": True, "operation": op, "result_json": json.dumps({"studio": STUDIO, "holdout_count": len(files), "sealed": True})}
        if op != "run_paired_eval":
            raise ValueError(f"unsupported evaluator operation: {op}")
        if not files:
            raise ValueError("no holdout brief files present")
        baseline_text = p["baseline_guidance"]
        candidate_text = p["candidate_guidance"]
        author_model = p.get("author_model", "anthropic/claude-fable-5-2")
        judge_model = p.get("judge_model", "openai/gpt-6.2-astra")
        limit = min(len(files), int(p.get("max_briefs", len(files))))
        rng = random.Random(int(p.get("seed", 2026)))
        wins = losses = ties = 0
        trials = []
        for idx, f in enumerate(files[:limit]):
            brief = zo.call("zo.file.read", {"file_id": f["id"], "format": "text"})["content"]["text"]
            out_base = _gen(zo, author_model, f"Write a sharp ~600-word Cinema Foundry v2 film Bible & pacing plan following this guidance:\n\n{baseline_text}", brief, effort="high")
            out_cand = _gen(zo, author_model, f"Write a sharp ~600-word Cinema Foundry v2 film Bible & pacing plan following this guidance:\n\n{candidate_text}", brief, effort="high")
            flip = rng.random() < 0.5
            a_txt, b_txt = (out_cand, out_base) if flip else (out_base, out_cand)
            verdict = json.loads(_gen(zo, judge_model, "Judge anonymized film treatments A vs B on a 0-10 scale for meaning/subtext, editing rhythm, visual/post-processing craft, originality and taste (no tidy-fable bias). Return strict JSON.", f"Brief:\n{brief}\n\n=== A ===\n{a_txt}\n\n=== B ===\n{b_txt}", effort="high", schema=JUDGE_SCHEMA))
            w = verdict["winner"]
            if w == "tie":
                ties += 1
                mapped = "tie"
            elif (w == "A" and flip) or (w == "B" and not flip):
                wins += 1
                mapped = "candidate"
            else:
                losses += 1
                mapped = "baseline"
            trials.append({"brief_index": idx + 1, "winner": mapped, "cand_score": verdict["score_a"] if flip else verdict["score_b"], "base_score": verdict["score_b"] if flip else verdict["score_a"], "reason_len": len(verdict["reason"])})
        decisive = wins + losses
        win_rate = round(wins / decisive, 4) if decisive else 0.5
        min_rate = float(p.get("min_win_rate", 0.6))
        passed = decisive > 0 and win_rate >= min_rate
        eid = f"ev_cf_{uuid.uuid4().hex[:12]}"
        zo.call("zo.database.execute", {
            "database_id": cfg["database_id"],
            "statements": [{
                "sql": "INSERT INTO render_studio.eval_runs (id, studio, candidate_label, baseline_label, target_kind, target_file_id, rubric_version, model_config, brief_count, wins, losses, ties, win_rate, passed, details) VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb,$9,$10,$11,$12,$13,$14,$15::jsonb)",
                "params": [eid, STUDIO, p.get("candidate_label", "candidate"), p.get("baseline_label", "baseline"), p.get("target_kind", "playbook"), p.get("target_file_id"), p.get("rubric_version", "cf-v2"), json.dumps({"author": author_model, "judge": judge_model}), limit, wins, losses, ties, win_rate, passed, json.dumps({"trials": trials})],
            }],
        })
        return {"ok": True, "operation": op, "result_json": json.dumps({"eval_run_id": eid, "brief_count": limit, "wins": wins, "losses": losses, "ties": ties, "win_rate": win_rate, "passed": passed, "trials": trials})}
    except Exception as exc:
        return {"ok": False, "operation": op, "result_json": json.dumps({"error": str(exc)})}
