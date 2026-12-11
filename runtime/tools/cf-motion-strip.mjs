#!/usr/bin/env node
/**
 * Cinema Foundry v2 Motion-Strip Verifier (cf-motion-strip.mjs).
 * Exempts shots explicitly marked `hold: true` in edit.json from `stalled_shots` count
 * so intentional cinema stillness is respected instead of flagged as a freeze bug.
 */
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";

const require = createRequire("/opt/cinema-foundry/package.json");
const { chromium } = require("playwright");

function parseArgs(argv) {
  const out = { width: 640, height: 360, samples: 5, shots: null };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--html") out.html = argv[++i];
    else if (a === "--out") out.out = argv[++i];
    else if (a === "--shots") out.shots = argv[++i].split(",").map(s => s.trim()).filter(Boolean);
    else if (a === "--samples") out.samples = Math.max(3, Math.min(8, Number(argv[++i]) || 5));
    else if (a === "--width") out.width = Number(argv[++i]);
    else if (a === "--height") out.height = Number(argv[++i]);
  }
  return out;
}

async function main() {
  const args = parseArgs(process.argv);
  if (!args.html || !args.out) {
    console.error("Usage: cf-motion-strip.mjs --html <film.html> --out <dir> [--shots C01,C02,...] [--samples 5]");
    process.exit(2);
  }
  const htmlPath = path.resolve(args.html);
  const outDir = path.resolve(args.out);
  fs.mkdirSync(outDir, { recursive: true });

  const browser = await chromium.launch({
    headless: true,
    args: ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--autoplay-policy=no-user-gesture-required"],
  });
  const page = await browser.newPage({ viewport: { width: args.width, height: args.height }, deviceScaleFactor: 1 });
  const errors = [];
  page.on("pageerror", e => errors.push(String(e)));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });

  await page.goto("file://" + htmlPath + "?clean=1", { waitUntil: "load", timeout: 45000 });
  await page.waitForFunction(() => !!window.__FILM__ && window.__FILM__.ready === true, null, { timeout: 30000 });

  const meta = await page.evaluate(() => {
    const f = window.__FILM__;
    f.setUI?.(false);
    f.pause?.();
    return { duration: Number(f.duration) || 60, shots: f.shots || [] };
  });

  let picked = [];
  if (args.shots && args.shots.length > 0) {
    const byId = new Map(meta.shots.map(s => [s.id, s]));
    for (const id of args.shots) if (byId.has(id)) picked.push(byId.get(id));
  }
  if (picked.length === 0 && meta.shots.length > 0) {
    // Pick up to 4 non-flash moving shots spanning the arc + up to 1 declared hold shot for explicit audit.
    const moving = meta.shots.filter(s => !s.hold && (s.end - s.start) >= 0.45);
    const pool = moving.length ? moving : meta.shots;
    const n = Math.min(4, pool.length);
    for (let i = 0; i < n; i++) {
      const idx = Math.min(pool.length - 1, Math.round((i / Math.max(1, n - 1)) * (pool.length - 1)));
      if (!picked.includes(pool[idx])) picked.push(pool[idx]);
    }
    const firstHold = meta.shots.find(s => s.hold && (s.end - s.start) >= 0.5 && !picked.includes(s));
    if (firstHold) picked.push(firstHold);
  }

  const rows = [];
  for (const sh of picked) {
    const s0 = Number(sh.start ?? 0);
    const s1 = Number(sh.end ?? s0 + 2);
    const span = Math.max(0.08, s1 - s0);
    const items = [];
    for (let k = 0; k < args.samples; k++) {
      const frac = 0.08 + (k / Math.max(1, args.samples - 1)) * 0.84;
      const t = Number(Math.min(meta.duration - 0.001, s0 + span * frac).toFixed(3));
      await page.evaluate(async (ts) => {
        await window.__FILM__.seek(ts);
        if (window.__FILM__.renderNow) await window.__FILM__.renderNow(ts);
        await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
      }, t);
      const fn = `strip_${sh.id}_${k}_t${t.toFixed(3).replace(".", "p")}.png`;
      await page.screenshot({ path: path.join(outDir, fn) });
      items.push({ k, t, frac: Number(frac.toFixed(2)), file: fn });
    }
    rows.push({ id: sh.id, name: sh.name, start: s0, end: s1, hold: !!sh.hold, items });
  }
  await browser.close();

  fs.writeFileSync(path.join(outDir, "motion-manifest.json"), JSON.stringify({ html: htmlPath, rows, errors }, null, 2));

  const py = `
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

out_dir = sys.argv[1]
manifest = json.load(open(os.path.join(out_dir, "motion-manifest.json")))
rows = manifest["rows"]
if not rows:
    json.dump({"strip": None, "shots": [], "stalled_shots": 0, "exempt_holds": 0, "error_count": len(manifest["errors"])}, open(os.path.join(out_dir, "motion-report.json"), "w"))
    sys.exit(0)
try:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 12)
except Exception:
    font = ImageFont.load_default()
tw, pad, bar_h = 300, 6, 22
tiles_per_row = len(rows[0]["items"])
sample_im = Image.open(os.path.join(out_dir, rows[0]["items"][0]["file"]))
th = max(1, int(round(sample_im.height * (tw / float(sample_im.width)))))
sheet = Image.new("RGB", (tiles_per_row * tw + (tiles_per_row + 1) * pad, len(rows) * (th + bar_h) + (len(rows) + 1) * pad), (8, 9, 12))

stats = []
for r_idx, row in enumerate(rows):
    prev, deltas = None, []
    is_hold = bool(row.get("hold"))
    for c_idx, item in enumerate(row["items"]):
        im = Image.open(os.path.join(out_dir, item["file"])).convert("RGB")
        small = np.asarray(im.resize((64, 36)), dtype=np.float32) / 255.0
        if prev is not None:
            deltas.append(float(np.abs(small - prev).mean()))
        prev = small
        thumb = im.resize((tw, th), Image.Resampling.LANCZOS)
        tile = Image.new("RGB", (tw, th + bar_h), (24, 22, 16) if is_hold else (15, 17, 24))
        tile.paste(thumb, (0, 0))
        d = ImageDraw.Draw(tile)
        tag = " [HOLD]" if is_hold else ""
        d.text((6, th + 4), f"{row['id']} t={item['t']:.2f}s ({int(item['frac']*100)}%){tag}", fill=(242, 214, 148) if is_hold else (225, 232, 242), font=font)
        sheet.paste(tile, (pad + c_idx * (tw + pad), pad + r_idx * (th + bar_h + pad)))
    mean_d = round(sum(deltas) / len(deltas), 4) if deltas else 0.0
    min_d = round(min(deltas), 4) if deltas else 0.0
    raw_static = mean_d < 0.008
    stats.append({
        "shot": row["id"],
        "name": row["name"],
        "hold": is_hold,
        "mean_motion_delta": mean_d,
        "min_step_delta": min_d,
        "stalled": (raw_static and not is_hold),
        "exempt_hold": is_hold,
    })

out_png = os.path.join(out_dir, "motion-strip.png")
sheet.save(out_png, optimize=True)
report = {
    "strip": out_png,
    "shots": stats,
    "stalled_shots": sum(1 for s in stats if s["stalled"]),
    "exempt_holds": sum(1 for s in stats if s["exempt_hold"]),
    "error_count": len(manifest["errors"]),
}
json.dump(report, open(os.path.join(out_dir, "motion-report.json"), "w"), indent=2)
print(json.dumps(report))
`;
  console.log(execFileSync("python3", ["-c", py, outDir], { encoding: "utf8" }).trim());
  if (errors.length > 0) process.exit(1);
}

main().catch(e => { console.error(e); process.exit(1); });
