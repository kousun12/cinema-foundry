#!/usr/bin/env node
/**
 * Cinema Foundry v2 offline MP4 exporter (cf-export-mp4.mjs).
 * Steps window.__FILM__.seek(t) + renderNow(t) at exact frame intervals and pipes
 * screenshots directly to FFmpeg (H.264 yuv420p +faststart + AAC 192k).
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
    "-f", "image2pipe", "-vcodec", "png", "-r", String(args.fps), "-i", "pipe:0",
  ];
  const hasAudio = args.audio && fs.existsSync(args.audio);
  if (hasAudio) {
    ffArgs.push("-ss", String(args.start), "-t", String(segDur), "-i", path.resolve(args.audio));
  }
  ffArgs.push(
    "-map", "0:v:0",
    ...(hasAudio ? ["-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest"] : []),
    "-c:v", "libx264", "-preset", args.preset === "preview" ? "veryfast" : "medium",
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

  for (let f = 0; f < totalFrames; f++) {
    const t = Math.min(dur - 0.0005, args.start + f / args.fps);
    await page.evaluate(async (ts) => {
      await window.__FILM__.seek(ts);
      if (window.__FILM__.renderNow) await window.__FILM__.renderNow(ts);
      await new Promise(r => requestAnimationFrame(r));
    }, t);
    const png = await page.screenshot({ type: "png" });
    if (!ff.stdin.write(png)) {
      await new Promise(r => ff.stdin.once("drain", r));
    }
    if (args.statusFile && (f % Math.max(1, Math.floor(args.fps)) === 0 || f === totalFrames - 1)) {
      fs.writeFileSync(args.statusFile, JSON.stringify({ state: "rendering", frame: f + 1, totalFrames, pct: Number((((f + 1) / totalFrames) * 100).toFixed(1)), elapsed_s: Number(((Date.now() - tStart) / 1000).toFixed(1)) }));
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
