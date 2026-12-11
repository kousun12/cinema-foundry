"""Protected Cinema Foundry v2 Voice-Over Function (`cf-vo`).

Sole Cinema Foundry principal holding `zo.model.generate_speech` (`elevenlabs/eleven-v4-turbo`).
Key adaptation for the Editing Room: transcribes and verifies each take via `assemblyai/universal`
(`timestamps: "word"`) on the COMPLETE RAW SOURCE TAKE before any `edit.json` slicing, so deliberate
mid-word interruptions and overlapping multi-voice cuts pass verbatim QA and emit accurate per-word
seconds arrays for `cf-audio-grid`.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.request
from difflib import SequenceMatcher
from typing import Any

STUDIO = "cinema-foundry"
SPEECH_MODEL = "elevenlabs/eleven-v4-turbo"
TRANSCRIBE_MODEL = "assemblyai/universal"
SSML_TAG_RE = re.compile(r"<\s*/?\s*[a-zA-Z][^>]*>")
BRACKET_TAG_RE = re.compile(r"\[([^\[\]]+)\]")
WORD_RE = re.compile(r"[a-z0-9']+")


def _norm_words(text: str) -> list[str]:
    return WORD_RE.findall((text or "").lower())


def detect_spoken_tags(clean_text: str, tagged_text: str, transcript: str) -> list[str]:
    clean_w, trans_w = _norm_words(clean_text), _norm_words(transcript)
    c_cnt, t_cnt = {}, {}
    for w in clean_w:
        c_cnt[w] = c_cnt.get(w, 0) + 1
    for w in trans_w:
        t_cnt[w] = t_cnt.get(w, 0) + 1
    c_join, t_join = " " + " ".join(clean_w) + " ", " " + " ".join(trans_w) + " "
    hits = []
    for raw in BRACKET_TAG_RE.findall(tagged_text or ""):
        phrase = " ".join(_norm_words(raw))
        if not phrase:
            continue
        if f" {phrase} " in t_join and f" {phrase} " not in c_join:
            hits.append(phrase)
            continue
        for tok in phrase.split():
            if len(tok) >= 4 and t_cnt.get(tok, 0) > c_cnt.get(tok, 0):
                hits.append(tok)
    return sorted(set(hits))


def _pick_time(w: dict[str, Any], *keys: str) -> float:
    for k in keys:
        if w.get(k) is not None:
            return float(w[k])
    return 0.0


def normalize_words(segments_or_words: Any) -> list[dict[str, Any]]:
    raw: list[dict[str, Any]] = []
    if isinstance(segments_or_words, list):
        for item in segments_or_words:
            if isinstance(item, dict) and isinstance(item.get("words"), list):
                raw.extend(item["words"])
            elif isinstance(item, dict) and ("text" in item or "word" in item):
                raw.append(item)
    scale = 0.001 if any(_pick_time(w, "end_second", "end_seconds", "end") > 1000 for w in raw) else 1.0
    return [
        {
            "text": str(w.get("text") or w.get("word") or ""),
            "start": round(_pick_time(w, "start_second", "start_seconds", "start") * scale, 4),
            "end": round(_pick_time(w, "end_second", "end_seconds", "end") * scale, 4),
        }
        for w in raw
    ]


class RuntimeZo:
    def __init__(self, context: Any, workspace_id: str, database_id: str):
        self.client = context.zo
        self.ws_id = workspace_id
        self.db_id = database_id

    def call(self, action: str, data: dict[str, Any], *, timeout: float = 90.0) -> dict[str, Any]:
        resp = self.client.request(
            "POST",
            "/zo-system-api/v1/invoke",
            json_body={"action": action, "input": data, "options": {"version": 1}},
            deadline_seconds=time.time() + timeout,
        )
        if resp.get("error"):
            raise RuntimeError(json.dumps(resp["error"]))
        return resp["result"]

    def sql(self, query: str, params: list[Any] | None = None, *, read: bool = False) -> list[list[Any]]:
        params = params or []
        if read:
            res = self.call("zo.database.query", {"database_id": self.db_id, "sql": query, "params": params})
        else:
            res = self.call("zo.database.execute", {"database_id": self.db_id, "statements": [{"sql": query, "params": params}]})
        if res.get("error"):
            raise RuntimeError(str(res["error"]))
        return res["results"][0]["rows"]


def _wait(zo: RuntimeZo, resp: dict[str, Any], max_wait: int = 300) -> dict[str, Any]:
    if "run_id" not in resp or resp.get("status") == "succeeded" or "audio" in resp or "text" in resp:
        return resp
    run_id = resp["run_id"]
    deadline = time.time() + max_wait
    while time.time() < deadline:
        time.sleep(min(int(resp.get("poll_after_seconds", 2)), 5))
        cur = zo.call("zo.model.get_run", {"workspace_id": zo.ws_id, "run_id": run_id})
        if cur.get("status") == "succeeded":
            return cur.get("result") or cur
        if cur.get("status") in ("failed", "cancelled", "expired"):
            raise RuntimeError(f"model_run_{cur.get('status')}: {cur.get('error')}")
    raise TimeoutError(f"timed out waiting for {run_id}")


def _file_meta(zo: RuntimeZo, file_id: str) -> tuple[str, str, int]:
    rd = zo.call("zo.file.read", {"file_id": file_id, "format": "url"})
    with urllib.request.urlopen(rd["content"]["url"], timeout=60) as r:
        raw = r.read()
    return rd.get("version_id") or "", hashlib.sha256(raw).hexdigest(), len(raw)


def _synth_raw_take(zo: RuntimeZo, *, voice_id: str, language: str, fmt: str, clean_text: str, tagged_text: str, max_raw_duration: float, dest_folder_id: str, filename: str, take_num: int, min_match: float = 0.78) -> dict[str, Any]:
    if SSML_TAG_RE.search(tagged_text):
        raise ValueError("unsupported SSML markup (<...>) in tagged_text")
    started = zo.call("zo.model.generate_speech", {
        "workspace_id": zo.ws_id,
        "model": SPEECH_MODEL,
        "text": tagged_text,
        "voice": voice_id,
        "language": language,
        "format": fmt,
        "mode": "background" if len(tagged_text) > 3000 else "direct",
        "destination": {"folder_id": dest_folder_id, "name": filename},
    })
    done = _wait(zo, started)
    audio = done.get("audio") or {}
    fid = audio.get("file_id")
    if not fid:
        raise RuntimeError(f"speech save failed: {audio}")
    vid, sha, blen = _file_meta(zo, fid)

    # Transcribe COMPLETE RAW source take before any EDL mid-word slicing
    tr = _wait(zo, zo.call("zo.model.transcribe", {
        "workspace_id": zo.ws_id,
        "model": TRANSCRIBE_MODEL,
        "audio": {"file_id": fid},
        "language": language,
        "timestamps": "word",
    }))
    transcript = tr.get("text") or tr.get("transcript") or ""
    words = normalize_words(tr.get("words") or tr.get("segments") or [])
    dur_s = audio.get("duration_seconds") or tr.get("duration_seconds") or (words[-1]["end"] if words else None)
    spoken = detect_spoken_tags(clean_text, tagged_text, transcript)
    c_str, t_str = " ".join(_norm_words(clean_text)), " ".join(_norm_words(transcript))
    score = round(SequenceMatcher(None, c_str, t_str).ratio(), 4) if c_str else 0.0
    reasons = []
    if spoken:
        reasons.append("spoken_tag_detected:" + ",".join(spoken))
    if score < min_match:
        reasons.append(f"raw_transcript_mismatch:{score}<{min_match}")
    if dur_s is not None and float(dur_s) > max_raw_duration:
        reasons.append(f"raw_duration_exceeds_cap:{float(dur_s):.2f}s>{max_raw_duration:.2f}s")
    return {
        "take_num": take_num,
        "file_id": fid,
        "version_id": vid,
        "sha256": sha,
        "byte_length": blen,
        "duration_seconds": float(dur_s) if dur_s is not None else None,
        "transcript": transcript,
        "words": words,
        "verified_on": "raw_source_take",
        "spoken_tag_detected": bool(spoken),
        "spoken_tags": spoken,
        "text_match_score": score,
        "passed": len(reasons) == 0,
        "failure_reasons": reasons,
        "speech_charge_usd": (done.get("charge") or {}).get("usd"),
        "transcribe_charge_usd": (tr.get("charge") or {}).get("usd"),
    }


def _render_line(zo: RuntimeZo, p: dict[str, Any]) -> dict[str, Any]:
    piece_id, line_id, voice_id = p["piece_id"], p["line_id"], p["voice_id"]
    speaker = p.get("speaker", "V1")
    lang, fmt = p.get("language", "en"), p.get("format", "mp3")
    dest = p["destination_folder_id"]
    env_r = zo.sql("SELECT vo_takes_per_line FROM render_studio.studio_envelopes WHERE studio=$1", [STUDIO], read=True)
    n_takes = int(p.get("takes", int(env_r[0][0]) if env_r else 3))
    if not (1 <= n_takes <= 5):
        raise ValueError("takes must be in [1, 5]")
    # Separate raw-take cap from optional EDL mid-word slice_end_sec so interrupts pass cleanly
    max_raw = float(p.get("max_raw_duration_seconds") or max(12.0, float(p.get("max_duration_seconds", 12.0))))
    min_match = float(p.get("min_match_score", 0.78))

    vo_row_id = f"vol_{hashlib.sha256(f'{piece_id}:{line_id}'.encode()).hexdigest()[:16]}"
    if p.get("persist", True):
        zo.sql(
            """INSERT INTO render_studio.vo_lines
               (id, piece_id, line_id, voice_id, language, format, shot_id, beat_ref, start_frame, max_duration_seconds, clean_text, tagged_text, tag_motivations, status)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13::jsonb,'pending')
               ON CONFLICT (piece_id, line_id) DO UPDATE SET
                voice_id=EXCLUDED.voice_id, clean_text=EXCLUDED.clean_text, tagged_text=EXCLUDED.tagged_text, status='pending'""",
            [vo_row_id, piece_id, line_id, voice_id, lang, fmt, p.get("shot_id", "C01"), p.get("beat_ref"), int(p.get("start_frame", 0)), max_raw, p["clean_text"], p["tagged_text"], json.dumps(p.get("tag_motivations") or [])],
        )

    takes = []
    for k in range(1, n_takes + 1):
        rec = _synth_raw_take(
            zo, voice_id=voice_id, language=lang, fmt=fmt,
            clean_text=p["clean_text"], tagged_text=p["tagged_text"],
            max_raw_duration=max_raw, dest_folder_id=dest,
            filename=f"{piece_id}_{speaker}_{line_id}_t{k}_{int(time.time())}.{fmt}",
            take_num=k, min_match=min_match,
        )
        tid = f"vot_{vo_row_id}_{k}"
        rec["id"] = tid
        if p.get("persist", True):
            zo.sql(
                """INSERT INTO render_studio.vo_takes
                   (id, vo_line_id, take_num, file_id, version_id, sha256, byte_length, duration_seconds, transcript, word_timings, spoken_tag_detected, text_match_score, passed, failure_reasons)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10::jsonb,$11,$12,$13,$14::jsonb)
                   ON CONFLICT (vo_line_id, take_num) DO UPDATE SET
                    file_id=EXCLUDED.file_id, version_id=EXCLUDED.version_id, sha256=EXCLUDED.sha256,
                    duration_seconds=EXCLUDED.duration_seconds, transcript=EXCLUDED.transcript,
                    word_timings=EXCLUDED.word_timings, spoken_tag_detected=EXCLUDED.spoken_tag_detected,
                    text_match_score=EXCLUDED.text_match_score, passed=EXCLUDED.passed, failure_reasons=EXCLUDED.failure_reasons""",
                [tid, vo_row_id, k, rec["file_id"], rec["version_id"], rec["sha256"], rec["byte_length"], rec["duration_seconds"], rec["transcript"], json.dumps(rec["words"]), rec["spoken_tag_detected"], rec["text_match_score"], rec["passed"], json.dumps(rec["failure_reasons"])],
            )
        takes.append(rec)

    passing = sorted([t for t in takes if t["passed"]], key=lambda t: (-t["text_match_score"], t["duration_seconds"] or 9999.0))
    best = passing[0] if passing else None
    st = "selected" if best else "escalated"
    if p.get("persist", True):
        zo.sql("UPDATE render_studio.vo_lines SET selected_take_id=$2, status=$3 WHERE id=$1", [vo_row_id, best["id"] if best else None, st])
    return {"vo_line_id": vo_row_id, "line_id": line_id, "speaker": speaker, "status": st, "selected_take": best, "takes": takes, "slice_hint": {"src_start": p.get("slice_start_sec", 0.0), "src_end": p.get("slice_end_sec")}}


def _audition(zo: RuntimeZo, p: dict[str, Any]) -> dict[str, Any]:
    out = []
    for v in p["voices"]:
        vid = v["voice_id"]
        rows = []
        for i, line in enumerate(p["lines"], 1):
            try:
                rec = _synth_raw_take(
                    zo, voice_id=vid, language=p.get("language", "en"), fmt=p.get("format", "mp3"),
                    clean_text=line["clean_text"], tagged_text=line.get("tagged_text", line["clean_text"]),
                    max_raw_duration=float(line.get("max_raw_duration_seconds", 20.0)),
                    dest_folder_id=p["destination_folder_id"],
                    filename=f"aud_{vid[:8]}_l{i}_{int(time.time())}.mp3", take_num=1,
                )
                rows.append({"line": i, "ok": True, **rec})
            except Exception as exc:
                rows.append({"line": i, "ok": False, "error": str(exc)})
        out.append({"voice_id": vid, "name": v.get("name"), "source_url": v.get("source_url"), "results": rows, "pass_count": sum(1 for r in rows if r.get("passed"))})
    return {"model": SPEECH_MODEL, "auditions": out}


def handler(input: dict[str, Any], context: Any) -> dict[str, Any]:
    with open(os.path.join(os.path.dirname(__file__), "config.json"), encoding="utf-8") as fh:
        cfg = json.load(fh)
    zo = RuntimeZo(context, cfg["workspace_id"], cfg["database_id"])
    op = input["operation"]
    payload = json.loads(input["payload_json"]) if isinstance(input.get("payload_json"), str) else (input.get("payload") or {})
    try:
        if op == "render_line":
            res = _render_line(zo, payload)
        elif op == "audition":
            res = _audition(zo, payload)
        else:
            raise ValueError(f"unsupported vo operation: {op}")
        return {"ok": True, "operation": op, "result_json": json.dumps(res, sort_keys=True)}
    except Exception as exc:
        return {"ok": False, "operation": op, "result_json": json.dumps({"error": str(exc)})}
