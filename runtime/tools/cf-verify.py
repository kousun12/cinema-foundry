#!/usr/bin/env python3
"""Cinema Foundry v2 split/detached verification gate (cf-verify.py).

Solves runtime v3's monolithic zo.machine.exec timeout by supporting individual steps
AND detached execution (`--detach` writes live state to <project>/qa/verify.status.json).

Steps: build, capture, grid, motion, audio, timeline, all
Usage:
  cf-verify --project /work/<slug> --step all --detach
  cf-verify --project /work/<slug> --status
  cf-verify --project /work/<slug> --step capture
"""
import argparse
import json
import os
import subprocess
import sys
import time

TOOLS = "/opt/cinema-foundry/tools"


def run_cmd(cmd):
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True)
    return {
        "rc": p.returncode,
        "elapsed_s": round(time.time() - t0, 2),
        "out": p.stdout.strip()[-2500:],
        "err": p.stderr.strip()[-1500:],
    }


def write_status(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(description="Cinema Foundry v2 verification gate v3.")
    ap.add_argument("--project", default=".")
    ap.add_argument("--step", default="all", choices=["build", "capture", "grid", "motion", "audio", "timeline", "all"])
    ap.add_argument("--detach", action="store_true", help="Launch in background and exit immediately with status path")
    ap.add_argument("--status", action="store_true", help="Print current verify.status.json and exit")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--width", type=int, default=960)
    ap.add_argument("--height", type=int, default=540)
    ap.add_argument("--motion-shots", default=None)
    ap.add_argument("--prev-frames", default=None, help="Previous round frames dir for before|after revision diff")
    ap.add_argument("--diff-shots", default=None)
    ap.add_argument("--words", default=None, help="Optional word-timings clip JSON for timeline strip")
    ap.add_argument("--poster-time", type=float, default=None)
    ap.add_argument("--skip-audio", action="store_true")
    ap.add_argument("--skip-motion", action="store_true")
    ap.add_argument("--perf", action="store_true")
    args = ap.parse_args()

    proj = os.path.abspath(args.project)
    qa_dir = os.path.join(proj, "qa")
    status_path = os.path.join(qa_dir, "verify.status.json")
    log_path = os.path.join(qa_dir, "verify.log")
    os.makedirs(qa_dir, exist_ok=True)

    if args.status:
        if not os.path.exists(status_path):
            print(json.dumps({"state": "not_started", "status_path": status_path}))
            sys.exit(0)
        print(open(status_path, encoding="utf-8").read())
        sys.exit(0)

    if args.detach:
        fwd = [sys.executable, os.path.abspath(__file__)] + [a for a in sys.argv[1:] if a != "--detach"]
        write_status(status_path, {"state": "starting", "project": proj, "step": args.step, "started_at": time.time(), "log": log_path})
        with open(log_path, "w", encoding="utf-8") as lf:
            proc = subprocess.Popen(fwd, stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
        print(json.dumps({"detached": True, "pid": proc.pid, "status_path": status_path, "log_path": log_path}))
        sys.exit(0)

    dist_html = os.path.join(proj, "dist", "film.html")
    frames_dir = os.path.join(qa_dir, "frames")
    motion_dir = os.path.join(qa_dir, "motion")
    audio_dir = os.path.join(qa_dir, "audio")
    for d in (frames_dir, motion_dir, audio_dir):
        os.makedirs(d, exist_ok=True)

    plan = [args.step] if args.step != "all" else ["build", "capture", "grid", "motion", "audio", "timeline"]
    if args.skip_motion and "motion" in plan:
        plan.remove("motion")
    if args.skip_audio:
        for s in ("audio", "timeline"):
            if s in plan:
                plan.remove(s)

    verdict = {
        "state": "running",
        "project": proj,
        "plan": plan,
        "current_step": None,
        "steps": {},
        "pass": True,
        "warnings": [],
        "started_at": time.time(),
    }
    write_status(status_path, verdict)

    for st in plan:
        verdict["current_step"] = st
        write_status(status_path, verdict)
        if st == "build":
            res = run_cmd(["python3", f"{TOOLS}/cf-build.py", "--project", proj, "--out", dist_html, "--check", "--json"])
        elif st == "capture":
            cmd = ["node", f"{TOOLS}/cf-capture.mjs", "--html", dist_html, "--out", frames_dir, "--width", str(args.width), "--height", str(args.height)]
            if args.perf:
                cmd.append("--perf")
            if args.poster_time is not None:
                cmd += ["--poster-time", str(args.poster_time)]
            res = run_cmd(cmd)
        elif st == "grid":
            cmd = ["python3", f"{TOOLS}/cf-grid.py", "--frames", frames_dir, "--out", os.path.join(qa_dir, "contact-sheet.png"), "--cols", str(args.cols)]
            if args.prev_frames:
                cmd += ["--prev-frames", args.prev_frames]
            if args.diff_shots:
                cmd += ["--diff-shots", args.diff_shots]
            res = run_cmd(cmd)
        elif st == "motion":
            cmd = ["node", f"{TOOLS}/cf-motion-strip.mjs", "--html", dist_html, "--out", motion_dir]
            if args.motion_shots:
                cmd += ["--shots", args.motion_shots]
            res = run_cmd(cmd)
        elif st == "audio":
            res = run_cmd(["node", f"{TOOLS}/cf-audio-check.mjs", "--html", dist_html, "--out", audio_dir])
        elif st == "timeline":
            wav = os.path.join(audio_dir, "mix.wav")
            edit_p = os.path.join(proj, "src", "edit.json")
            grid_p = os.path.join(proj, "src", "audio_grid.json")
            strip_p = os.path.join(qa_dir, "timeline-strip.png")
            if not os.path.exists(wav):
                res = {"rc": 0, "elapsed_s": 0, "out": "skipped (no mix.wav)", "err": ""}
            else:
                cmd = ["python3", f"{TOOLS}/cf-audio-grid.py", "--audio", wav, "--strip", strip_p]
                if os.path.exists(edit_p):
                    cmd += ["--edit", edit_p]
                if args.words and os.path.exists(args.words):
                    cmd += ["--words", args.words]
                elif os.path.exists(grid_p):
                    # Preserve already-locked word spans on visual timeline strip rendering
                    existing = json.load(open(grid_p, encoding="utf-8"))
                    if existing.get("words"):
                        wtmp = os.path.join(audio_dir, "_words_from_grid.json")
                        json.dump(existing["words"], open(wtmp, "w", encoding="utf-8"))
                        cmd += ["--words", wtmp]
                res = run_cmd(cmd)
        verdict["steps"][st] = res
        if res["rc"] != 0:
            verdict["pass"] = False
            if st == "build":
                break
        write_status(status_path, verdict)

    try:
        cap = json.load(open(os.path.join(frames_dir, "capture-report.json"), encoding="utf-8"))
        verdict["determinism"] = cap.get("determinism")
        verdict["perf"] = cap.get("perf")
        verdict["outbound_network"] = len(cap.get("networkAttempts") or [])
        verdict["bytes"] = cap.get("bytes")
    except Exception:
        pass
    try:
        vt = json.load(open(os.path.join(frames_dir, "visual-telemetry.json"), encoding="utf-8"))
        verdict["visual"] = {k: vt[k] for k in ("frame_count", "flat_frames", "dark_frames", "bright_frames", "mean_luma_overall", "mean_frame_delta", "nearly_identical_pairs")}
        if vt["flat_frames"] or vt["dark_frames"] or vt["bright_frames"]:
            verdict["warnings"].append("Visual telemetry flagged flat, dark, or bright frames.")
    except Exception:
        pass
    try:
        mt = json.load(open(os.path.join(motion_dir, "motion-report.json"), encoding="utf-8"))
        verdict["motion"] = {"stalled_shots": mt.get("stalled_shots", 0), "exempt_holds": mt.get("exempt_holds", 0)}
        if mt.get("stalled_shots", 0) > 0:
            verdict["warnings"].append("Motion strip flagged stalled non-hold shot(s).")
    except Exception:
        pass
    try:
        au = json.load(open(os.path.join(audio_dir, "audio-report.json"), encoding="utf-8"))
        verdict["audio"] = {k: au.get(k) for k in ("pass", "durationSec", "peakDb", "rmsDb", "clippedSamples", "nanSamples", "silentWindows", "totalWindows")}
    except Exception:
        pass

    verdict["artifacts"] = {
        "html": dist_html,
        "poster": os.path.join(qa_dir, "poster.png"),
        "contact_sheet": os.path.join(qa_dir, "contact-sheet.png"),
        "cut_pairs": os.path.join(qa_dir, "cut-pairs.png"),
        "thumb_320": os.path.join(qa_dir, "thumb-320.png"),
        "motion_strip": os.path.join(motion_dir, "motion-strip.png"),
        "timeline_strip": os.path.join(qa_dir, "timeline-strip.png"),
        "before_after": os.path.join(qa_dir, "before-after.png") if args.prev_frames else None,
        "mix_wav": os.path.join(audio_dir, "mix.wav"),
    }
    verdict["current_step"] = None
    verdict["state"] = "done" if verdict["pass"] else "failed"
    verdict["elapsed_total_s"] = round(time.time() - verdict["started_at"], 2)
    write_status(status_path, verdict)
    print(json.dumps(verdict, indent=2))
    sys.exit(0 if verdict["pass"] else 1)


if __name__ == "__main__":
    main()
