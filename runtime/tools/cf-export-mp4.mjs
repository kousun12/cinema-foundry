#!/usr/bin/env node
/**
 * Cinema Foundry v2 offline MP4 exporter (cf-export-mp4.mjs).
 * Steps window.__FILM__.seek(t) at exact frame intervals and pipes high-quality
 * CDP screenshots directly to FFmpeg (H.264 yuv420p +faststart + AAC 192k).
 *
 * Optimizations over naive page.screenshot(png) + double renderNow():
 *   - Calls seek(t) once per frame (seek() already renders deterministically).
 *   - Uses CDP Page.captureScreenshot (JPEG q96 -> FFmpeg mjpeg pipe), avoiding
 *     Playwright's per-frame font-check timeout and CPU PNG encoding (~4.5x faster).
 *   - Reuses the captured frame buffer across consecutive frames of an explicit
 *     `hold: true` cut (when fade == 1) without re-rasterizing identical pixels.
 *
 * Presets:
 *   --preset preview : 1280x720 @ 12 fps (fast rhythm & audio listening check)
 *   --preset master  : 1920x1080 @ 24 fps (shareable export; override with --fps 30|60)
 */
import fs from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";
import { createRequire } from "node:module";

const require = createRequire("/opt/cinema-foundry/package.json");
const { chromium } = require("playwright");

function parseArgs(argv) {
  const out = { preset: "master", width: null, height: null, fps: null, crf: null, audio: null, start: 0, end: null, statusFile: null };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--html") out.html = argv[++i];
    else if (a === "--out") out.out = argv[++i];
    else if (a === "--preset") out.preset = argv[++i];
    else if (a === "--width") out.width = Number(argv[++i]);
    else if (a === "--height") out.height = Number(argv[++i]);
    else if (a === "--fps") out.fps = Number(argv[++i]);
    else if (a === "--crf") out.crf = Number(argv[++i]);
    else if (a === "--audio") out.audio = argv[++i];
    else if (a === "--start") out.start = Number(argv[++i]);
    else if (a === "--end") out.end = Number(argv[++i]);
    else if (a === "--status-file") out.statusFile = argv[++i];
  }
  const p = out.preset === "preview"
    ? { width: 1280, height: 720, fps: 12, crf: 24 }
    : { width: 1920, height: 1080, fps: 24, crf: 18 };
  out.width = out.width || p.width;
  out.height = out.height || p.height;
  out.fps = out.fps || p.fps;
  out.crf = out.crf ?? p.crf;
  return out;
}

async function main() {
  const args = parseArgs(process.argv);
  if (!args.html || !args.out) {
    console.error("Usage: cf-export-mp4 --html <film.html> --out <film.mp4> [--preset preview|master] [--audio mix.wav] [--width W --height H --fps F]");
    process.exit(2);
  }
  const htmlPath = path.resolve(args.html);
  const outPath = path.resolve(args.out);
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  const tStart = Date.now();

  const browser = await chromium.launch({
    headless: true,
    args: ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--autoplay-policy=no-user-gesture-required"],
  });
  const page = await browser.newPage({ viewport: { width: args.width, height: args.height }, deviceScaleFactor: 1 });
  const cdp = await page.context().newCDPSession(page);
  await page.goto("file://" + htmlPath + "?clean=1", { waitUntil: "load", timeout: 45000 });
  await page.waitForFunction(() => !!window.__FILM__ && window.__FILM__.ready === true, null, { timeout: 30000 });

  const dur = await page.evaluate(() => {
    window.__FILM__.setUI?.(false);
    window.__FILM__.pause?.();
    return Number(window.__FILM__.duration) || 60;
  });
  const segEnd = args.end !== null ? Math.min(dur, args.end) : dur;
  const segDur = Math.max(1 / args.fps, segEnd - args.start);
  const totalFrames = Math.max(1, Math.round(segDur * args.fps));

  const ffArgs = [
    "-y", "-v", "error",
    "-f", "image2pipe", "-vcodec", "mjpeg", "-r", String(args.fps), "-i", "pipe:0",
  ];
  const hasAudio = args.audio && fs.existsSync(args.audio);
  if (hasAudio) {
    ffArgs.push("-ss", String(args.start), "-t", String(segDur), "-i", path.resolve(args.audio));
  }
  ffArgs.push(
    "-map", "0:v:0",
    ...(hasAudio ? ["-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest"] : []),
    "-c:v", "libx264", "-preset", args.preset === "preview" ? "veryfast" : "fast",
    "-crf", String(args.crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
    outPath,
  );

  const ff = spawn("ffmpeg", ffArgs, { stdio: ["pipe", "inherit", "pipe"] });
  let ffErr = "";
  ff.stderr.on("data", d => { ffErr += d.toString(); });
  const ffDone = new Promise((resolve, reject) => {
    ff.on("error", reject);
    ff.on("close", code => (code === 0 ? resolve() : reject(new Error(`ffmpeg exit ${code}: ${ffErr}`))));
  });

  let lastHoldKey = null;
  let lastBuf = null;
  let holdReused = 0;

  for (let f = 0; f < totalFrames; f++) {
    const t = Math.min(dur - 0.0005, args.start + f / args.fps);
    const holdKey = await page.evaluate((ts) => {
      if (!window.CF || !window.CF.edit || !window.CF.edit.evaluate) return null;
      const ev = window.CF.edit.evaluate(ts);
      if (ev && ev.cut && ev.cut.hold && ev.fade === 1 && !ev.cut.overlay) {
        return `${ev.cut.id}@${ev.localT}`;
      }
      return null;
    }, t);

    let jpg;
    if (holdKey && holdKey === lastHoldKey && lastBuf) {
      jpg = lastBuf;
      holdReused++;
    } else {
      await page.evaluate(async (ts) => {
        await window.__FILM__.seek(ts);
      }, t);
      const { data } = await cdp.send("Page.captureScreenshot", { format: "jpeg", quality: 96 });
      jpg = Buffer.from(data, "base64");
      lastHoldKey = holdKey;
      lastBuf = jpg;
    }

    if (!ff.stdin.write(jpg)) {
      await new Promise(r => ff.stdin.once("drain", r));
    }
    if (args.statusFile && (f % Math.max(1, Math.floor(args.fps)) === 0 || f === totalFrames - 1)) {
      fs.writeFileSync(args.statusFile, JSON.stringify({
        state: "rendering",
        frame: f + 1,
        totalFrames,
        holdReused,
        pct: Number((((f + 1) / totalFrames) * 100).toFixed(1)),
        elapsed_s: Number(((Date.now() - tStart) / 1000).toFixed(1)),
      }));
    }
  }
  ff.stdin.end();
  await ffDone;
  await browser.close();

  const bytes = fs.statSync(outPath).size;
  const result = {
    ok: true,
    state: "done",
    out: outPath,
    preset: args.preset,
    width: args.width,
    height: args.height,
    fps: args.fps,
    frames: totalFrames,
    hold_reused: holdReused,
    duration_sec: Number(segDur.toFixed(3)),
    has_audio: !!hasAudio,
    bytes,
    mb: Number((bytes / (1024 * 1024)).toFixed(3)),
    elapsed_s: Number(((Date.now() - tStart) / 1000).toFixed(1)),
  };
  if (args.statusFile) fs.writeFileSync(args.statusFile, JSON.stringify(result, null, 2));
  console.log(JSON.stringify(result));
}

main().catch(err => {
  console.error(err);
  process.exit(1);
});
