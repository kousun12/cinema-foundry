#!/usr/bin/env node
/**
 * Cinema Foundry v2 capture, cut-boundary & determinism verifier (cf-capture.mjs).
 * - Captures head + midpoint frame for EVERY shot/cut (so brief 2-8 frame interjections never vanish).
 * - Captures adjacent cut-boundary pairs (t_cut - 1f | t_cut + 0f) for jump/dropout inspection.
 * - Captures optional poster frame (--poster-time, default 0.35 * duration at 1280x720).
 * - Runs out-of-order seek(t) pixel-diff determinism probe against in-order renders.
 * - Verifies zero runtime console/page errors and zero outbound network requests.
 */
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";

const require = createRequire("/opt/cinema-foundry/package.json");
const { chromium } = require("playwright");

function parseArgs(argv) {
  const out = {
    width: 960,
    height: 540,
    auto: 0,
    times: null,
    headMid: true,
    cutPairs: true,
    maxCutPairs: 24,
    determinism: true,
    detTol: 0.008,
    perf: false,
    poster: true,
    posterTime: null,
    settleMs: 0,
    blockNetwork: true,
  };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--html") out.html = argv[++i];
    else if (a === "--out") out.out = argv[++i];
    else if (a === "--times") { out.times = argv[++i].split(",").map(Number).filter(n => !Number.isNaN(n)); out.headMid = false; }
    else if (a === "--auto") { out.auto = Number(argv[++i]); out.headMid = false; }
    else if (a === "--width") out.width = Number(argv[++i]);
    else if (a === "--height") out.height = Number(argv[++i]);
    else if (a === "--no-head-mid") out.headMid = false;
    else if (a === "--no-cut-pairs") out.cutPairs = false;
    else if (a === "--max-cut-pairs") out.maxCutPairs = Number(argv[++i]);
    else if (a === "--no-determinism") out.determinism = false;
    else if (a === "--det-tol") out.detTol = Number(argv[++i]);
    else if (a === "--no-poster") out.poster = false;
    else if (a === "--poster-time") out.posterTime = Number(argv[++i]);
    else if (a === "--settle-ms") out.settleMs = Number(argv[++i]);
    else if (a === "--perf") out.perf = true;
  }
  return out;
}

async function seekAndFlush(page, t, settleMs) {
  const diag = await page.evaluate(async (ts) => {
    const t0 = performance.now();
    let stats = null;
    if (window.__FILM__?.seek) await window.__FILM__.seek(ts);
    if (window.__FILM__?.renderNow) stats = await window.__FILM__.renderNow(ts);
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const dt = performance.now() - t0;
    const shot = window.__FILM__?.currentShot ? window.__FILM__.currentShot(ts) : null;
    return { renderMs: Number(dt.toFixed(1)), stats, shot };
  }, t);
  if (settleMs > 0) await page.waitForTimeout(settleMs);
  return diag;
}

function fmtT(t) {
  return t.toFixed(3).replace(".", "p");
}

async function main() {
  const args = parseArgs(process.argv);
  if (!args.html || !args.out) {
    console.error("Usage: cf-capture.mjs --html <film.html> --out <dir> [--width 960] [--height 540] [--perf]");
    process.exit(2);
  }
  const htmlPath = path.resolve(args.html);
  const outDir = path.resolve(args.out);
  const cutsDir = path.join(outDir, "cuts");
  const detDir = path.join(outDir, "det");
  fs.mkdirSync(outDir, { recursive: true });
  fs.mkdirSync(cutsDir, { recursive: true });
  fs.mkdirSync(detDir, { recursive: true });

  const errors = [];
  const warnings = [];
  const networkAttempts = [];

  const browser = await chromium.launch({
    headless: true,
    args: [
      "--no-sandbox",
      "--use-gl=angle",
      "--use-angle=swiftshader",
      "--enable-webgl",
      "--ignore-gpu-blocklist",
      "--autoplay-policy=no-user-gesture-required",
    ],
  });
  const context = await browser.newContext({
    viewport: { width: args.width, height: args.height },
    deviceScaleFactor: 1,
  });
  if (args.blockNetwork) {
    await context.route("**/*", (route) => {
      const url = route.request().url();
      if (url.startsWith("file://") || url.startsWith("data:") || url.startsWith("blob:")) {
        return route.continue();
      }
      networkAttempts.push(url);
      errors.push({ type: "outbound_network_blocked", url });
      return route.abort();
    });
  }
  const page = await context.newPage();
  page.on("pageerror", err => errors.push({ type: "pageerror", message: String(err) }));
  page.on("console", msg => {
    if (msg.type() === "error") errors.push({ type: "console.error", message: msg.text() });
    else if (msg.type() === "warning") warnings.push(msg.text());
  });
  page.on("requestfailed", req => {
    const url = req.url();
    if (!networkAttempts.includes(url)) {
      errors.push({ type: "requestfailed", url, failure: req.failure()?.errorText });
    }
  });

  await page.goto("file://" + htmlPath + "?clean=1", { waitUntil: "load", timeout: 45000 });
  await page.waitForFunction(() => !!window.__FILM__ && window.__FILM__.ready === true, null, { timeout: 30000 });

  const meta = await page.evaluate(() => {
    const f = window.__FILM__;
    if (typeof f.setUI === "function") f.setUI(false);
    if (typeof f.pause === "function") f.pause();
    const tc = document.getElementById("title-card");
    const tcDisplay = tc ? getComputedStyle(tc).display : "none";
    return {
      hasHook: true,
      ready: !!f.ready,
      version: f.version || null,
      compat: f.compat || null,
      title: f.title || document.title,
      duration: Number(f.duration) || 60,
      fps: Number(f.fps) || 24,
      shots: Array.isArray(f.shots) ? f.shots : [],
      postPresets: Array.isArray(f.postPresets) ? f.postPresets : [],
      titleCardHiddenDisplay: tcDisplay,
    };
  });

  if (meta.titleCardHiddenDisplay !== "none") {
    errors.push({ type: "title_card_not_display_none", display: meta.titleCardHiddenDisplay });
  }

  const dur = meta.duration;
  const fps = meta.fps || 24;
  const frameSec = 1.0 / fps;

  // Build capture queue
  const queue = [];
  if (args.times && args.times.length > 0) {
    args.times.forEach((t, i) => queue.push({ role: "custom", shotId: `T${String(i).padStart(2, "0")}`, t }));
  } else if (args.auto > 0 || meta.shots.length === 0) {
    const n = args.auto > 0 ? args.auto : 12;
    for (let i = 0; i < n; i++) {
      queue.push({ role: "auto", shotId: `A${String(i).padStart(2, "0")}`, t: Number((((i + 0.5) / n) * dur).toFixed(3)) });
    }
  } else {
    for (const s of meta.shots) {
      const s0 = Number(s.start ?? s.t0 ?? 0);
      const s1 = Number(s.end ?? s.t1 ?? s0 + 2);
      const span = Math.max(frameSec * 0.5, s1 - s0);
      const framesCount = Math.max(1, Math.round(span * fps));
      const baseMeta = {
        shotId: s.id,
        shotName: s.name || s.id,
        source: s.source || "main",
        start: s0,
        end: s1,
        durationSec: Number(span.toFixed(3)),
        durationFrames: framesCount,
        hold: !!s.hold,
        camera: s.camera || "default",
        postPreset: s.postPreset || "filmic-optical",
      };
      if (args.headMid) {
        const tHead = Math.min(s1 - frameSec * 0.15, s0 + Math.min(frameSec * 0.5, span * 0.12));
        const tMid = s0 + span * 0.5;
        queue.push({ role: "head", t: Number(Math.max(0, tHead).toFixed(3)), ...baseMeta });
        queue.push({ role: "mid", t: Number(Math.min(dur - 0.001, tMid).toFixed(3)), ...baseMeta });
      } else {
        queue.push({ role: "mid", t: Number(Math.min(dur - 0.001, s0 + span * 0.5).toFixed(3)), ...baseMeta });
      }
    }
  }

  const frames = [];
  for (let i = 0; i < queue.length; i++) {
    const item = queue[i];
    const diag = await seekAndFlush(page, item.t, args.settleMs);
    const fname = `frame_${String(i).padStart(3, "0")}_${item.shotId}_${item.role}_t${fmtT(item.t)}.png`;
    await page.screenshot({ path: path.join(outDir, fname) });
    frames.push({ index: i, file: fname, ...item, renderMs: diag.renderMs, stats: diag.stats });
  }

  // Adjacent cut-boundary pairs: (t_cut - 1f | t_cut + 0f)
  const cutPairs = [];
  if (args.cutPairs && meta.shots.length >= 2) {
    const allCuts = [];
    for (let i = 1; i < meta.shots.length; i++) {
      allCuts.push({ idx: i, from: meta.shots[i - 1], to: meta.shots[i], t: Number(meta.shots[i].start) });
    }
    const stride = Math.max(1, Math.ceil(allCuts.length / args.maxCutPairs));
    const chosen = allCuts.filter((_, k) => k % stride === 0).slice(0, args.maxCutPairs);
    for (const c of chosen) {
      const tBefore = Number(Math.max(0, c.t - frameSec).toFixed(4));
      const tAfter = Number(Math.min(dur - 0.001, c.t + frameSec * 0.15).toFixed(4));
      await seekAndFlush(page, tBefore, 0);
      const fBefore = `cut_${String(c.idx).padStart(2, "0")}_a_${c.from.id}_t${fmtT(tBefore)}.png`;
      await page.screenshot({ path: path.join(cutsDir, fBefore) });
      await seekAndFlush(page, tAfter, 0);
      const fAfter = `cut_${String(c.idx).padStart(2, "0")}_b_${c.to.id}_t${fmtT(tAfter)}.png`;
      await page.screenshot({ path: path.join(cutsDir, fAfter) });
      cutPairs.push({
        index: c.idx,
        tCut: c.t,
        fromId: c.from.id,
        toId: c.to.id,
        fromPreset: c.from.postPreset || "",
        toPreset: c.to.postPreset || "",
        tBefore,
        tAfter,
        fileBefore: `cuts/${fBefore}`,
        fileAfter: `cuts/${fAfter}`,
      });
    }
  }

  // Out-of-order seek(t) determinism probe
  let determinism = null;
  if (args.determinism) {
    const pts = [
      Number((dur * 0.12).toFixed(3)),
      Number((dur * 0.42).toFixed(3)),
      Number((dur * 0.81).toFixed(3)),
    ];
    if (meta.shots.length >= 2) {
      pts.push(Number(Math.min(dur - 0.01, meta.shots[1].start + frameSec * 2).toFixed(3)));
    }
    const uniqAsc = Array.from(new Set(pts)).sort((a, b) => a - b);
    const revOrder = [...uniqAsc].reverse();
    // Forward pass
    for (let i = 0; i < uniqAsc.length; i++) {
      await seekAndFlush(page, uniqAsc[i], 0);
      await page.screenshot({ path: path.join(detDir, `fwd_${i}.png`) });
    }
    // Reverse out-of-order pass
    for (let i = 0; i < revOrder.length; i++) {
      const origIdx = uniqAsc.indexOf(revOrder[i]);
      await seekAndFlush(page, revOrder[i], 0);
      await page.screenshot({ path: path.join(detDir, `rev_${origIdx}.png`) });
    }
    const pyDiff = `
import json, os, sys
import numpy as np
from PIL import Image
det_dir, times_json, tol = sys.argv[1], sys.argv[2], float(sys.argv[3])
times = json.loads(times_json)
rows = []
for i, t in enumerate(times):
    a = np.asarray(Image.open(os.path.join(det_dir, f"fwd_{i}.png")).convert("RGB"), dtype=np.float32) / 255.0
    b = np.asarray(Image.open(os.path.join(det_dir, f"rev_{i}.png")).convert("RGB"), dtype=np.float32) / 255.0
    diff = np.abs(a - b)
    rows.append({"t": t, "mean_abs_diff": round(float(diff.mean()), 6), "max_abs_diff": round(float(diff.max()), 5), "exact": bool(diff.max() == 0.0)})
max_mean = max((r["mean_abs_diff"] for r in rows), default=0.0)
print(json.dumps({"pass": max_mean <= tol, "tolerance": tol, "max_mean_abs_diff": max_mean, "exact_all": all(r["exact"] for r in rows), "samples": rows}))
`;
    determinism = JSON.parse(execFileSync("python3", ["-c", pyDiff, detDir, JSON.stringify(uniqAsc), String(args.detTol)], { encoding: "utf8" }).trim());
    if (!determinism.pass) {
      errors.push({ type: "seek_determinism_failed", max_mean_abs_diff: determinism.max_mean_abs_diff, tolerance: args.detTol });
    }
  }

  let posterFile = null;
  if (args.poster) {
    await page.setViewportSize({ width: 1280, height: 720 });
    const pt = args.posterTime !== null ? args.posterTime : Number((dur * 0.35).toFixed(3));
    await seekAndFlush(page, pt, 0);
    posterFile = path.join(path.dirname(outDir), "poster.png");
    await page.screenshot({ path: posterFile });
    await page.setViewportSize({ width: args.width, height: args.height });
  }

  let perf = null;
  if (args.perf) {
    const samples = [];
    for (let i = 0; i < 8; i++) {
      const ts = ((i + 0.5) / 8) * dur;
      const d = await seekAndFlush(page, ts, 0);
      samples.push({ t: Number(ts.toFixed(2)), ms: d.renderMs });
    }
    const avgMs = samples.reduce((a, b) => a + b.ms, 0) / samples.length;
    const maxMs = Math.max(...samples.map(s => s.ms));
    perf = { avgMs: Number(avgMs.toFixed(1)), maxMs: Number(maxMs.toFixed(1)), samples };
  }

  await browser.close();

  const report = {
    html: htmlPath,
    bytes: fs.statSync(htmlPath).size,
    viewport: { width: args.width, height: args.height },
    meta,
    frameCount: frames.length,
    frames,
    cutPairCount: cutPairs.length,
    cutPairs,
    determinism,
    posterFile,
    perf,
    networkAttempts,
    errorCount: errors.length,
    errors,
    warningCount: warnings.length,
    warnings: warnings.slice(0, 20),
  };
  const reportPath = path.join(outDir, "capture-report.json");
  fs.writeFileSync(reportPath, JSON.stringify(report, null, 2));
  console.log(JSON.stringify({
    ok: errors.length === 0,
    bytes: report.bytes,
    version: meta.version,
    duration: dur,
    shots: meta.shots.length,
    frames: frames.length,
    cutPairs: cutPairs.length,
    titleCardDisplay: meta.titleCardHiddenDisplay,
    determinism: determinism ? { pass: determinism.pass, exact: determinism.exact_all, maxMeanDiff: determinism.max_mean_abs_diff } : null,
    perf: perf ? { avgMs: perf.avgMs, maxMs: perf.maxMs } : null,
    outboundNetwork: networkAttempts.length,
    errors: errors.length,
    reportPath,
  }));
  if (errors.length > 0) process.exit(1);
}

main().catch(err => {
  console.error(err);
  process.exit(1);
});
