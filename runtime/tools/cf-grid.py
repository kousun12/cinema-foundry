#!/usr/bin/env python3
"""Cinema Foundry v2 visual proxy sheet builder (cf-grid.py).

Produces:
  1. contact-sheet.png  — every captured head + midpoint frame with duration badges (e.g. 0.25s/6f, HOLD, preset)
  2. cut-pairs.png      — adjacent (t_cut - 1f | t_cut + 0f) boundary pairs
  3. thumb-320.png      — 320x180 thumbnail legibility sheet (one midpoint per shot)
  4. before-after.png   — optional same-view horizontal diff sheet (--prev-frames <dir>) for revision rounds r > 1
  5. visual-telemetry.json — luminance, saturation, flat/dark/bright frame detection
"""
import argparse
import json
import math
import os
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def load_font(size=12):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def build_contact_sheet(frames_dir, frames, out_path, cols, tile_w=384):
    if not frames:
        return
    font = load_font(12)
    sample = Image.open(os.path.join(frames_dir, frames[0]["file"]))
    tile_h = max(1, int(round(sample.height * (tile_w / float(sample.width)))))
    bar_h = 26
    pad = 6
    rows = math.ceil(len(frames) / cols)
    sheet = Image.new("RGB", (cols * tile_w + (cols + 1) * pad, rows * (tile_h + bar_h) + (rows + 1) * pad), (9, 10, 14))
    for idx, fr in enumerate(frames):
        r, c = divmod(idx, cols)
        im = Image.open(os.path.join(frames_dir, fr["file"])).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        tile = Image.new("RGB", (tile_w, tile_h + bar_h), (17, 19, 27))
        tile.paste(im, (0, 0))
        draw = ImageDraw.Draw(tile)
        sid = fr.get("shotId", f"F{idx}")
        role = fr.get("role", "")
        t = fr.get("t", 0.0)
        d_s = fr.get("durationSec")
        d_f = fr.get("durationFrames")
        preset = (fr.get("postPreset") or "")[:14]
        dur_tag = f"{d_s:.2f}s/{d_f}f" if d_s is not None and d_f is not None else ""
        hold_tag = " [HOLD]" if fr.get("hold") else ""
        lbl = f"{sid} {role} t={t:.2f}s {dur_tag}{hold_tag}"
        draw.text((6, tile_h + 6), lbl[:52], fill=(234, 236, 242), font=font)
        if preset:
            pw = len(preset) * 7 + 8
            draw.rectangle([tile_w - pw - 4, 4, tile_w - 4, 21], fill=(8, 10, 15))
            draw.text((tile_w - pw, 6), preset, fill=(235, 192, 128), font=font)
        if d_f is not None and d_f <= 10:
            ftxt = f"FLASH {d_f}f"
            fw = len(ftxt) * 7 + 12
            draw.rectangle([4, 4, 4 + fw, 21], fill=(176, 38, 30))
            draw.text((10, 6), ftxt, fill=(255, 255, 255), font=font)
        sheet.paste(tile, (pad + c * (tile_w + pad), pad + r * (tile_h + bar_h + pad)))
    sheet.save(out_path, optimize=True)


def build_cut_pairs(frames_dir, cut_pairs, out_path, cols=2, half_w=320):
    if not cut_pairs:
        return False
    font = load_font(12)
    sample = Image.open(os.path.join(frames_dir, cut_pairs[0]["fileBefore"]))
    half_h = max(1, int(round(sample.height * (half_w / float(sample.width)))))
    gap = 3
    pair_w = half_w * 2 + gap
    bar_h = 24
    pad = 8
    rows = math.ceil(len(cut_pairs) / cols)
    sheet = Image.new("RGB", (cols * pair_w + (cols + 1) * pad, rows * (half_h + bar_h) + (rows + 1) * pad), (8, 9, 12))
    for idx, cp in enumerate(cut_pairs):
        r, c = divmod(idx, cols)
        ia = Image.open(os.path.join(frames_dir, cp["fileBefore"])).convert("RGB").resize((half_w, half_h), Image.Resampling.LANCZOS)
        ib = Image.open(os.path.join(frames_dir, cp["fileAfter"])).convert("RGB").resize((half_w, half_h), Image.Resampling.LANCZOS)
        tile = Image.new("RGB", (pair_w, half_h + bar_h), (18, 20, 28))
        tile.paste(ia, (0, 0))
        tile.paste(ib, (half_w + gap, 0))
        draw = ImageDraw.Draw(tile)
        draw.rectangle([half_w, 0, half_w + gap - 1, half_h], fill=(242, 180, 75))
        p_note = f"  [{cp.get('fromPreset','')} -> {cp.get('toPreset','')}]" if cp.get("fromPreset") != cp.get("toPreset") else ""
        lbl = f"CUT @{cp['tCut']:.3f}s: {cp['fromId']} (-1f) | {cp['toId']} (+0f){p_note}"
        draw.text((6, half_h + 5), lbl[:86], fill=(238, 238, 244), font=font)
        sheet.paste(tile, (pad + c * (pair_w + pad), pad + r * (half_h + bar_h + pad)))
    sheet.save(out_path, optimize=True)
    return True


def build_thumb_strip(frames_dir, frames, out_path, cols=4):
    mids = [f for f in frames if f.get("role") in ("mid", "auto", "custom")] or frames
    if not mids:
        return False
    font = load_font(11)
    tw, th = 320, 180
    bar_h = 20
    pad = 6
    rows = math.ceil(len(mids) / cols)
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * pad, rows * (th + bar_h) + (rows + 1) * pad), (10, 10, 13))
    for idx, fr in enumerate(mids):
        r, c = divmod(idx, cols)
        im = Image.open(os.path.join(frames_dir, fr["file"])).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        tile = Image.new("RGB", (tw, th + bar_h), (18, 19, 24))
        tile.paste(im, (0, 0))
        d = ImageDraw.Draw(tile)
        d.text((6, th + 3), f"{fr.get('shotId','')} · {fr.get('shotName','')[:24]} ({fr.get('durationSec',0):.2f}s)", fill=(224, 228, 236), font=font)
        sheet.paste(tile, (pad + c * (tw + pad), pad + r * (th + bar_h + pad)))
    sheet.save(out_path, optimize=True)
    return True


def build_before_after(prev_dir, cur_dir, cur_frames, out_path, shots_filter=None, half_w=420):
    prev_rep_path = os.path.join(prev_dir, "capture-report.json")
    if not os.path.exists(prev_rep_path):
        return None
    prev_rep = json.load(open(prev_rep_path, encoding="utf-8"))
    prev_map = {(f.get("shotId"), f.get("role")): f for f in prev_rep.get("frames", [])}
    pairs = []
    for cf in cur_frames:
        if cf.get("role") != "mid":
            continue
        if shots_filter and cf.get("shotId") not in shots_filter:
            continue
        pf = prev_map.get((cf.get("shotId"), "mid"))
        if pf and os.path.exists(os.path.join(prev_dir, pf["file"])):
            pairs.append((pf, cf))
    if not pairs:
        return None
    font = load_font(12)
    sample = Image.open(os.path.join(cur_dir, pairs[0][1]["file"]))
    half_h = max(1, int(round(sample.height * (half_w / float(sample.width)))))
    gap, bar_h, pad = 4, 24, 8
    row_w = half_w * 2 + gap
    sheet = Image.new("RGB", (row_w + pad * 2, len(pairs) * (half_h + bar_h) + (len(pairs) + 1) * pad), (9, 10, 14))
    deltas = []
    for idx, (pf, cf) in enumerate(pairs):
        ia = Image.open(os.path.join(prev_dir, pf["file"])).convert("RGB").resize((half_w, half_h), Image.Resampling.LANCZOS)
        ib = Image.open(os.path.join(cur_dir, cf["file"])).convert("RGB").resize((half_w, half_h), Image.Resampling.LANCZOS)
        diff = float(np.abs(np.asarray(ia, dtype=np.float32) - np.asarray(ib, dtype=np.float32)).mean() / 255.0)
        deltas.append({"shot": cf.get("shotId"), "mean_abs_delta": round(diff, 4)})
        tile = Image.new("RGB", (row_w, half_h + bar_h), (17, 19, 26))
        tile.paste(ia, (0, 0))
        tile.paste(ib, (half_w + gap, 0))
        d = ImageDraw.Draw(tile)
        d.rectangle([half_w, 0, half_w + gap - 1, half_h], fill=(95, 195, 255))
        d.text((6, half_h + 5), f"{cf.get('shotId')} BEFORE (t={pf.get('t',0):.2f}s) | AFTER (t={cf.get('t',0):.2f}s)   mean_delta={diff:.4f}", fill=(235, 238, 245), font=font)
        sheet.paste(tile, (pad, pad + idx * (half_h + bar_h + pad)))
    sheet.save(out_path, optimize=True)
    return {"path": out_path, "count": len(pairs), "deltas": deltas}


def compute_telemetry(frames_dir, frames):
    stats = []
    prev_small = None
    deltas = []
    identical = 0
    for fr in frames:
        im = Image.open(os.path.join(frames_dir, fr["file"])).convert("RGB")
        arr = np.asarray(im, dtype=np.float32) / 255.0
        lum = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
        ml, sl = float(lum.mean()), float(lum.std())
        small = np.asarray(im.resize((64, 36)), dtype=np.float32) / 255.0
        delta = None
        if prev_small is not None and fr.get("role") == "mid":
            delta = float(np.abs(small - prev_small).mean())
            deltas.append(delta)
            if delta < 0.006:
                identical += 1
        if fr.get("role") == "mid":
            prev_small = small
        stats.append({
            "file": fr["file"],
            "shotId": fr.get("shotId"),
            "role": fr.get("role"),
            "t": fr.get("t"),
            "mean_luma": round(ml, 4),
            "std_luma": round(sl, 4),
            "flat": sl < 0.018,
            "dark": ml < 0.035,
            "bright": ml > 0.94,
            "delta_prev_mid": round(delta, 4) if delta is not None else None,
        })
    return {
        "frame_count": len(stats),
        "flat_frames": sum(1 for s in stats if s["flat"]),
        "dark_frames": sum(1 for s in stats if s["dark"]),
        "bright_frames": sum(1 for s in stats if s["bright"]),
        "mean_luma_overall": round(float(np.mean([s["mean_luma"] for s in stats])), 4) if stats else 0.0,
        "mean_frame_delta": round(float(np.mean(deltas)), 4) if deltas else 0.0,
        "nearly_identical_pairs": identical,
        "frames": stats,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", required=True)
    ap.add_argument("--out", required=True, help="Output contact-sheet.png path")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--prev-frames", default=None, help="Previous round qa/frames dir for before|after hstack diff")
    ap.add_argument("--diff-shots", default=None, help="Optional comma-separated shot IDs for before|after diff")
    args = ap.parse_args()

    frames_dir = os.path.abspath(args.frames)
    qa_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(qa_dir, exist_ok=True)
    rep_path = os.path.join(frames_dir, "capture-report.json")
    if os.path.exists(rep_path):
        rep = json.load(open(rep_path, encoding="utf-8"))
        frames = rep.get("frames", [])
        cut_pairs = rep.get("cutPairs", [])
    else:
        pngs = sorted(f for f in os.listdir(frames_dir) if f.endswith(".png"))
        frames = [{"file": f, "shotId": f"F{i:02d}", "role": "mid", "t": i} for i, f in enumerate(pngs)]
        cut_pairs = []

    if not frames:
        print("ERROR: no frames to grid", file=sys.stderr)
        sys.exit(2)

    build_contact_sheet(frames_dir, frames, args.out, args.cols)
    cut_path = os.path.join(qa_dir, "cut-pairs.png")
    has_cuts = build_cut_pairs(frames_dir, cut_pairs, cut_path)
    thumb_path = os.path.join(qa_dir, "thumb-320.png")
    has_thumbs = build_thumb_strip(frames_dir, frames, thumb_path)

    diff_info = None
    if args.prev_frames:
        filt = {s.strip() for s in args.diff_shots.split(",") if s.strip()} if args.diff_shots else None
        diff_info = build_before_after(os.path.abspath(args.prev_frames), frames_dir, frames, os.path.join(qa_dir, "before-after.png"), filt)

    tel = compute_telemetry(frames_dir, frames)
    tel_path = os.path.join(frames_dir, "visual-telemetry.json")
    json.dump(tel, open(tel_path, "w", encoding="utf-8"), indent=2)
    print(json.dumps({
        "contact_sheet": args.out,
        "cut_pairs": cut_path if has_cuts else None,
        "thumb_320": thumb_path if has_thumbs else None,
        "before_after": diff_info,
        "telemetry": {k: tel[k] for k in ("frame_count", "flat_frames", "dark_frames", "bright_frames", "mean_luma_overall", "mean_frame_delta", "nearly_identical_pairs")},
    }))


if __name__ == "__main__":
    main()
