#!/usr/bin/env python3
"""Cinema Foundry v2 audio beat/onset/RMS-drop extractor & waveform timeline renderer (cf-audio-grid.py).

Pure Python + numpy + ffmpeg/ffprobe + Pillow (no scipy required).
Usage:
  cf-audio-grid --audio mix.mp3 --out src/audio_grid.json [--edit src/edit.json]
                [--words words_spec.json] [--strip qa/timeline-strip.png]
                [--bpm-hint 108] [--beats-per-bar 4]

words_spec.json format (optional):
  [
    {"speaker": "A", "at": 1.2, "src_start": 0.0, "src_end": 2.1, "words": [{"text": "We", "start": 0.05, "end": 0.18}, ...]}
  ]
  (Timestamps inside AssemblyAI responses in milliseconds are auto-converted when max > 1000.)
"""
import argparse
import json
import os
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def probe_mp3_padding(path):
    """Read container start_time / MP3 Xing/LAME encoder delay in seconds (0 if WAV/absent)."""
    try:
        raw = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "stream=codec_name,start_time,initial_padding:format=start_time,duration",
            "-of", "json", path,
        ], text=True)
        info = json.loads(raw)
        stream = (info.get("streams") or [{}])[0]
        codec = (stream.get("codec_name") or "").lower()
        st = float(stream.get("start_time") or info.get("format", {}).get("start_time") or 0.0)
        if st > 0 and st < 0.2:
            return round(st, 5)
        pad_samples = int(stream.get("initial_padding") or 0)
        if pad_samples > 0:
            return round(pad_samples / 44100.0, 5)
        if codec == "mp3":
            # Standard LAME/MPEG1-L3 decoder+encoder priming (~1105-1152 samples @ 44.1kHz ≈ 0.025s)
            return 0.02506
    except Exception:
        pass
    return 0.0


def decode_mono_f32(path, sr=22050):
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", path,
        "-f", "f32le", "-acodec", "pcm_f32le", "-ac", "1", "-ar", str(sr), "-",
    ])
    arr = np.frombuffer(raw, dtype="<f4").copy()
    arr = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
    return arr


def spectral_flux(y, sr=22050, n_fft=1024, hop=256):
    if len(y) < n_fft:
        return np.zeros(1, dtype=np.float32), hop / sr
    n_frames = 1 + (len(y) - n_fft) // hop
    win = np.hanning(n_fft).astype(np.float32)
    idx = np.arange(n_fft)[None, :] + np.arange(n_frames)[:, None] * hop
    frames = y[idx] * win[None, :]
    mag = np.log1p(8.0 * np.abs(np.fft.rfft(frames, axis=1)))
    diff = np.maximum(0.0, mag[1:] - mag[:-1])
    flux = diff.mean(axis=1)
    flux = np.concatenate([[0.0], flux])
    if flux.max() > 1e-8:
        flux = flux / float(flux.max())
    return flux.astype(np.float32), hop / float(sr)


def pick_peaks(env, hop_sec, min_sep_sec=0.14, thresh_rel=0.22, local_win_sec=0.8):
    n = len(env)
    if n < 3:
        return []
    win = max(3, int(round(local_win_sec / hop_sec)))
    kernel = np.ones(win, dtype=np.float32) / win
    local_mean = np.convolve(env, kernel, mode="same")
    min_sep = max(1, int(round(min_sep_sec / hop_sec)))
    global_floor = float(np.percentile(env, 65)) * 0.65
    peaks = []
    last = -min_sep
    for i in range(1, n - 1):
        v = float(env[i])
        if v >= env[i - 1] and v > env[i + 1] and v > max(global_floor, float(local_mean[i]) + thresh_rel * 0.42):
            if i - last >= min_sep:
                peaks.append({"t": round(i * hop_sec, 3), "strength": round(min(1.0, v), 3)})
                last = i
            elif peaks and v > peaks[-1]["strength"]:
                peaks[-1] = {"t": round(i * hop_sec, 3), "strength": round(min(1.0, v), 3)}
                last = i
    return peaks


def estimate_tempo_and_beats(flux, hop_sec, duration, bpm_hint=None, beats_per_bar=4):
    fps = 1.0 / hop_sec
    if bpm_hint and 45 <= bpm_hint <= 200:
        bpm = float(bpm_hint)
    elif len(flux) > int(fps * 3):
        centered = flux - flux.mean()
        ac = np.correlate(centered, centered, mode="full")[len(centered) - 1:]
        lo = max(1, int(round(fps * 60.0 / 168.0)))
        hi = min(len(ac) - 1, int(round(fps * 60.0 / 62.0)))
        if hi > lo:
            lags = np.arange(lo, hi)
            bpms = 60.0 * fps / lags
            # Gentle perceptual prior centered near 108 BPM
            prior = np.exp(-0.5 * ((np.log2(bpms / 108.0)) / 0.55) ** 2)
            best_lag = int(lags[int(np.argmax(ac[lo:hi] * prior))])
            bpm = float(60.0 * fps / best_lag)
        else:
            bpm = 100.0
    else:
        bpm = 100.0

    spb = 60.0 / bpm
    period_f = spb * fps
    # Find strongest phase offset inside [0, spb)
    n_phases = max(8, int(round(period_f)))
    best_score, best_phase = -1.0, 0.0
    for p in range(n_phases):
        idxs = np.arange(p, len(flux), period_f).astype(int)
        idxs = idxs[idxs < len(flux)]
        if len(idxs) == 0:
            continue
        sc = float(flux[idxs].sum())
        if sc > best_score:
            best_score = sc
            best_phase = p * hop_sec

    beats = []
    t = best_phase
    while t < duration - 0.02:
        # Snap gently within +/- 45 ms to strongest onset frame
        c = int(round(t * fps))
        r = max(1, int(round(0.045 * fps)))
        lo, hi = max(0, c - r), min(len(flux), c + r + 1)
        snapped = (lo + int(np.argmax(flux[lo:hi]))) * hop_sec if hi > lo and flux[lo:hi].max() > 0.25 else t
        beats.append(round(float(snapped), 3))
        t += spb
    downbeats = [b for i, b in enumerate(beats) if i % max(1, beats_per_bar) == 0]
    return round(bpm, 2), beats, downbeats


def compute_rms_and_drops(y, sr, hop_sec=0.05):
    hop = max(1, int(round(sr * hop_sec)))
    n = max(1, int(np.ceil(len(y) / hop)))
    vals = []
    for i in range(n):
        seg = y[i * hop:(i + 1) * hop]
        rms = float(np.sqrt(np.mean(seg * seg))) if len(seg) else 0.0
        vals.append(round(rms, 4))
    peak = max(vals) if vals else 1.0
    norm = [round(v / peak, 4) for v in vals] if peak > 1e-6 else vals
    drops = []
    for i in range(4, len(norm) - 1):
        prev_avg = sum(norm[i - 4:i]) / 4.0
        cur_avg = (norm[i] + norm[i + 1]) * 0.5
        if prev_avg >= 0.32 and cur_avg <= prev_avg * 0.38:
            t = round(i * hop_sec, 3)
            if not drops or t - drops[-1] >= 0.4:
                drops.append(t)
    return {"hop_sec": hop_sec, "values": norm}, drops


def load_words(words_path):
    if not words_path or not os.path.exists(words_path):
        return []
    raw = json.load(open(words_path, encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("clips") or raw.get("words") or []
    out = []
    for item in raw:
        if "words" in item:
            spk = str(item.get("speaker") or "V1")
            at = float(item.get("at") or 0.0)
            s0 = float(item.get("src_start") or 0.0)
            s1 = float(item.get("src_end")) if item.get("src_end") is not None else 1e9
            wlist = item.get("words") or []
            scale = 0.001 if any(float(w.get("end", 0)) > 1000 for w in wlist) else 1.0
            for w in wlist:
                ws = float(w.get("start", 0)) * scale
                we = float(w.get("end", ws + 0.05)) * scale
                if we <= s0 or ws >= s1:
                    continue
                clipped = we > s1
                out.append({
                    "speaker": spk,
                    "text": str(w.get("text") or w.get("word") or "") + ("—" if clipped else ""),
                    "start": round(at + max(0.0, ws - s0), 3),
                    "end": round(at + max(0.02, min(we, s1) - s0), 3),
                    "truncated": clipped,
                })
        elif "start" in item and ("text" in item or "word" in item):
            out.append({
                "speaker": str(item.get("speaker") or "V1"),
                "text": str(item.get("text") or item.get("word") or ""),
                "start": round(float(item["start"]), 3),
                "end": round(float(item.get("end", float(item["start"]) + 0.1)), 3),
                "truncated": bool(item.get("truncated", False)),
            })
    out.sort(key=lambda x: (x["start"], x["speaker"]))
    return out


def render_timeline_strip(y, sr, grid, edit, out_path, width=1680, height=340):
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    dur = max(0.1, float(edit.get("duration") if edit else grid["duration_sec"]))
    im = Image.new("RGB", (width, height), (11, 13, 18))
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 11)
        font_sm = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 10)
    except Exception:
        font = font_sm = ImageFont.load_default()

    pad_l, pad_r = 14, 14
    plot_w = width - pad_l - pad_r
    def x_of(t):
        return pad_l + int(round(max(0.0, min(1.0, t / dur)) * plot_w))

    # Bands: 0..24 header, 26..86 cuts lane, 90..158 word spans, 162..308 waveform+beats+onsets, 310..340 time ticks
    d.rectangle([0, 0, width, 24], fill=(18, 21, 29))
    cuts = (edit or {}).get("cuts", [])
    hdr = f"TIMELINE STRIP · dur={dur:.2f}s · bpm={grid['bpm']} · pad={grid['mp3_padding_sec']*1000:.1f}ms · beats={len(grid['beats'])} · onsets={len(grid['onsets'])} · drops={len(grid['rms_drops'])} · words={len(grid['words'])} · cuts={len(cuts)}"
    d.text((pad_l, 6), hdr, fill=(232, 236, 244), font=font)

    # Cuts lane
    d.rectangle([pad_l, 28, width - pad_r, 84], fill=(17, 19, 27), outline=(42, 46, 58))
    preset_colors = {
        "filmic-optical": (48, 72, 102),
        "depth-optic": (62, 58, 108),
        "ink-plate": (110, 96, 68),
        "print-riso": (136, 56, 54),
        "stark-flash": (196, 48, 42),
    }
    fps = float((edit or {}).get("fps") or 24)
    for idx, c in enumerate(cuts):
        x0, x1 = x_of(float(c["start"])), x_of(float(c["end"]))
        col = preset_colors.get(c.get("postPreset", ""), (60, 74, 88))
        if c.get("hold") and c.get("postPreset") != "stark-flash":
            col = (118, 92, 40)
        d.rectangle([x0, 30, max(x0 + 1, x1 - 1), 82], fill=col, outline=(12, 14, 18))
        span = float(c["end"]) - float(c["start"])
        if x1 - x0 >= 44:
            d.text((x0 + 3, 34), str(c.get("id", f"C{idx+1}")), fill=(250, 250, 252), font=font)
            d.text((x0 + 3, 50), f"{span:.2f}s", fill=(224, 228, 235), font=font_sm)
            tag = "HOLD" if c.get("hold") else f"{int(round(span*fps))}f"
            d.text((x0 + 3, 64), tag, fill=(246, 212, 134), font=font_sm)

    # Words lane (supports multi-speaker staggered tracks)
    d.rectangle([pad_l, 90, width - pad_r, 156], fill=(15, 17, 24), outline=(38, 42, 54))
    speakers = sorted({w.get("speaker", "V1") for w in grid.get("words", [])})
    spk_colors = [(74, 162, 142), (186, 120, 62), (146, 108, 194), (92, 148, 206)]
    lane_h = max(14, min(28, 60 // max(1, len(speakers))))
    for w in grid.get("words", []):
        si = speakers.index(w.get("speaker", "V1"))
        y0 = 93 + (si * (lane_h + 2)) % 48
        x0, x1 = x_of(w["start"]), max(x_of(w["start"]) + 2, x_of(w["end"]))
        col = (214, 68, 62) if w.get("truncated") else spk_colors[si % len(spk_colors)]
        d.rectangle([x0, y0, x1, y0 + lane_h - 2], fill=col)
        if x1 - x0 >= 28:
            d.text((x0 + 2, y0 + 1), w["text"][:10], fill=(10, 12, 16), font=font_sm)
    if not speakers:
        d.text((pad_l + 8, 116), "(no spoken word timestamps — instrumental / procedural track)", fill=(115, 122, 138), font=font_sm)

    # Waveform + beats + onsets + drops
    wy0, wy1 = 164, 306
    wmid = (wy0 + wy1) // 2
    whalf = (wy1 - wy0) // 2 - 4
    d.rectangle([pad_l, wy0, width - pad_r, wy1], fill=(13, 15, 22), outline=(42, 46, 58))
    d.line([(pad_l, wmid), (width - pad_r, wmid)], fill=(38, 44, 56), width=1)
    for b in grid.get("beats", []):
        bx = x_of(b)
        d.line([(bx, wy0 + 1), (bx, wy1 - 1)], fill=(34, 48, 66), width=1)
    for db in grid.get("downbeats", []):
        bx = x_of(db)
        d.line([(bx, wy0 + 1), (bx, wy1 - 1)], fill=(64, 98, 136), width=1)
    for dr in grid.get("rms_drops", []):
        dx = x_of(dr)
        d.rectangle([dx - 2, wy0 + 1, dx + 2, wy1 - 1], fill=(70, 32, 46))
    if len(y) > 0:
        peak = max(1e-5, float(np.max(np.abs(y))))
        total_samples = int(round(dur * sr))
        for px in range(plot_w):
            s0 = int(px * total_samples / plot_w)
            s1 = max(s0 + 1, int((px + 1) * total_samples / plot_w))
            if s0 >= len(y):
                break
            seg = y[s0:min(len(y), s1)]
            amp = float(np.max(np.abs(seg))) / peak
            h = max(1, int(round(amp * whalf)))
            d.line([(pad_l + px, wmid - h), (pad_l + px, wmid + h)], fill=(122, 198, 178), width=1)
    for on in grid.get("onsets", []):
        ox = x_of(on["t"])
        oh = int(round(on["strength"] * 18))
        d.line([(ox, wy0), (ox, wy0 + oh)], fill=(246, 186, 84), width=2)
    # Full-height cut boundary hairlines
    for c in cuts[1:]:
        cx = x_of(float(c["start"]))
        d.line([(cx, 28), (cx, wy1)], fill=(242, 180, 75), width=1)

    # Time axis ticks
    step = 1.0 if dur <= 20 else (2.0 if dur <= 45 else 5.0)
    t = 0.0
    while t <= dur + 1e-4:
        tx = x_of(t)
        d.line([(tx, wy1), (tx, wy1 + 5)], fill=(150, 158, 176), width=1)
        d.text((min(width - 44, tx + 2), wy1 + 8), f"{t:.0f}s", fill=(168, 176, 194), font=font_sm)
        t += step

    im.save(out_path, optimize=True)


def main():
    ap = argparse.ArgumentParser(description="Extract audio_grid.json and render waveform+cut timeline strip.")
    ap.add_argument("--audio", required=True, help="Input audio file (mp3/wav)")
    ap.add_argument("--out", default=None, help="Output audio_grid.json path")
    ap.add_argument("--edit", default=None, help="Optional src/edit.json for cut boundary overlay")
    ap.add_argument("--words", default=None, help="Optional speaker/word-timestamp clip JSON")
    ap.add_argument("--strip", default=None, help="Optional output timeline-strip.png path")
    ap.add_argument("--bpm-hint", type=float, default=None)
    ap.add_argument("--beats-per-bar", type=int, default=4)
    ap.add_argument("--sr", type=int, default=22050)
    ap.add_argument("--trim-pad", action="store_true", help="Shift extracted events by detected MP3 lead-in padding")
    args = ap.parse_args()

    y = decode_mono_f32(args.audio, sr=args.sr)
    pad_sec = probe_mp3_padding(args.audio)
    if args.trim_pad and pad_sec > 0:
        cut = min(len(y), int(round(pad_sec * args.sr)))
        y = y[cut:]
    duration = len(y) / float(args.sr)
    flux, hop_sec = spectral_flux(y, sr=args.sr)
    onsets = pick_peaks(flux, hop_sec)
    bpm, beats, downbeats = estimate_tempo_and_beats(flux, hop_sec, duration, args.bpm_hint, args.beats_per_bar)
    rms_env, drops = compute_rms_and_drops(y, args.sr, hop_sec=0.05)
    words = load_words(args.words)

    grid = {
        "version": 1,
        "source": os.path.basename(args.audio),
        "bpm": bpm,
        "beats_per_bar": args.beats_per_bar,
        "duration_sec": round(duration, 3),
        "mp3_padding_sec": pad_sec,
        "beats": beats,
        "downbeats": downbeats,
        "onsets": onsets,
        "rms_drops": drops,
        "rms_envelope": rms_env,
        "words": words,
    }
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        json.dump(grid, open(args.out, "w", encoding="utf-8"), indent=2)
    edit = json.load(open(args.edit, encoding="utf-8")) if args.edit and os.path.exists(args.edit) else None
    if args.strip:
        render_timeline_strip(y, args.sr, grid, edit, args.strip)

    print(json.dumps({
        "ok": True,
        "duration_sec": grid["duration_sec"],
        "bpm": bpm,
        "mp3_padding_sec": pad_sec,
        "beats": len(beats),
        "downbeats": len(downbeats),
        "onsets": len(onsets),
        "rms_drops": len(drops),
        "words": len(words),
        "out": args.out,
        "strip": args.strip,
    }))


if __name__ == "__main__":
    main()
