#!/usr/bin/env node
/**
 * Cinema Foundry v2 offline audio verifier (cf-audio-check.mjs).
 * Renders window.__FILM__.renderAudioOffline(sampleRate), checks finite values,
 * peak, clipping, RMS, silent spans, writes mix.wav, saves audio-report.json,
 * and prints a compact per-window RMS summary line to stdout.
 */
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire("/opt/cinema-foundry/package.json");
const { chromium } = require("playwright");

function parseArgs(argv) {
  const out = { sr: 24000, winSec: 2 };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--html") out.html = argv[++i];
    else if (a === "--out") out.out = argv[++i];
    else if (a === "--sr") out.sr = Number(argv[++i]);
    else if (a === "--win") out.winSec = Number(argv[++i]);
  }
  return out;
}

function writeWavFromInt16Buffer(filePath, rawPcmStereo, sampleRate) {
  const numCh = 2;
  const blockAlign = numCh * 2;
  const dataBytes = rawPcmStereo.length;
  const header = Buffer.alloc(44);
  header.write("RIFF", 0);
  header.writeUInt32LE(36 + dataBytes, 4);
  header.write("WAVE", 8);
  header.write("fmt ", 12);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20);
  header.writeUInt16LE(numCh, 22);
  header.writeUInt32LE(sampleRate, 24);
  header.writeUInt32LE(sampleRate * blockAlign, 28);
  header.writeUInt16LE(blockAlign, 32);
  header.writeUInt16LE(16, 34);
  header.write("data", 36);
  header.writeUInt32LE(dataBytes, 40);
  fs.writeFileSync(filePath, Buffer.concat([header, rawPcmStereo]));
}

async function main() {
  const args = parseArgs(process.argv);
  if (!args.html || !args.out) {
    console.error("Usage: cf-audio-check.mjs --html <film.html> --out <dir> [--sr 24000]");
    process.exit(2);
  }
  const htmlPath = path.resolve(args.html);
  const outDir = path.resolve(args.out);
  fs.mkdirSync(outDir, { recursive: true });

  const browser = await chromium.launch({
    headless: true,
    args: ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--autoplay-policy=no-user-gesture-required"],
  });
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", e => errors.push(String(e)));

  await page.goto("file://" + htmlPath + "?clean=1", { waitUntil: "load", timeout: 45000 });
  await page.waitForFunction(() => !!window.__FILM__ && window.__FILM__.ready === true, null, { timeout: 30000 });

  const res = await page.evaluate(async ({ sr, winSec }) => {
    const f = window.__FILM__;
    if (!f || typeof f.renderAudioOffline !== "function") return { supported: false };
    const rendered = await f.renderAudioOffline(sr);
    if (!rendered || !rendered.left) return { supported: false, reason: "empty_return" };
    const L = rendered.left;
    const R = rendered.right || rendered.left;
    const n = L.length;
    let peak = 0, clipped = 0, sumSq = 0, nanCount = 0;
    const winLen = Math.max(1, Math.floor(sr * winSec));
    const windows = [];
    for (let start = 0; start < n; start += winLen) {
      const end = Math.min(n, start + winLen);
      let wSq = 0, wPeak = 0;
      for (let i = start; i < end; i++) {
        const l = L[i], r = R[i];
        if (!Number.isFinite(l) || !Number.isFinite(r)) { nanCount++; continue; }
        const a = Math.max(Math.abs(l), Math.abs(r));
        if (a > peak) peak = a;
        if (a > wPeak) wPeak = a;
        if (a >= 0.995) clipped++;
        const sq = 0.5 * (l * l + r * r);
        sumSq += sq;
        wSq += sq;
      }
      const rms = Math.sqrt(wSq / Math.max(1, end - start));
      windows.push({
        t0: Number((start / sr).toFixed(2)),
        t1: Number((end / sr).toFixed(2)),
        rmsDb: rms > 1e-7 ? Number((20 * Math.log10(rms)).toFixed(1)) : -120,
        peakDb: wPeak > 1e-7 ? Number((20 * Math.log10(wPeak)).toFixed(1)) : -120,
      });
    }
    const rms = Math.sqrt(sumSq / Math.max(1, n));
    const int16 = new Int16Array(n * 2);
    for (let i = 0; i < n; i++) {
      const l = Number.isFinite(L[i]) ? Math.max(-1, Math.min(1, L[i])) : 0;
      const r = Number.isFinite(R[i]) ? Math.max(-1, Math.min(1, R[i])) : 0;
      int16[i * 2] = Math.round(l * 32767);
      int16[i * 2 + 1] = Math.round(r * 32767);
    }
    const bytes = new Uint8Array(int16.buffer);
    const parts = [];
    const chunk = 0x6000; // divisible by 3 so base64 chunks concat cleanly
    for (let i = 0; i < bytes.length; i += chunk) {
      parts.push(btoa(String.fromCharCode.apply(null, bytes.subarray(i, i + chunk))));
    }
    return {
      supported: true,
      sampleRate: sr,
      durationSec: Number((n / sr).toFixed(2)),
      peak: Number(peak.toFixed(4)),
      peakDb: peak > 1e-7 ? Number((20 * Math.log10(peak)).toFixed(2)) : -120,
      rmsDb: rms > 1e-7 ? Number((20 * Math.log10(rms)).toFixed(2)) : -120,
      clippedSamples: clipped,
      nanSamples: nanCount,
      silentWindows: windows.filter(w => w.rmsDb < -60).length,
      totalWindows: windows.length,
      windows,
      pcm16StereoB64: parts.join(""),
    };
  }, { sr: args.sr, winSec: args.winSec });

  await browser.close();

  if (!res.supported) {
    const out = { supported: false, reason: res.reason || "no_hook", errors, pass: false };
    fs.writeFileSync(path.join(outDir, "audio-report.json"), JSON.stringify(out, null, 2));
    console.log(JSON.stringify(out));
    process.exit(1);
  }

  const raw = Buffer.from(res.pcm16StereoB64, "base64");
  const wavPath = path.join(outDir, "mix.wav");
  writeWavFromInt16Buffer(wavPath, raw, res.sampleRate);
  delete res.pcm16StereoB64;

  const summary = {
    ...res,
    wavPath,
    errors,
    pass: errors.length === 0 && res.nanSamples === 0 && res.peak > 0.015 && res.peak < 0.999 && res.silentWindows < Math.ceil(res.totalWindows * 0.65),
  };
  fs.writeFileSync(path.join(outDir, "audio-report.json"), JSON.stringify(summary, null, 2));
  const winLine = summary.windows.map(w => `${w.t0.toFixed(0)}s:${w.rmsDb <= -99 ? "sil" : w.rmsDb.toFixed(0)}dB`).join(" ");
  console.log(JSON.stringify({
    supported: true,
    pass: summary.pass,
    durationSec: summary.durationSec,
    peakDb: summary.peakDb,
    rmsDb: summary.rmsDb,
    clippedSamples: summary.clippedSamples,
    nanSamples: summary.nanSamples,
    silentWindows: `${summary.silentWindows}/${summary.totalWindows}`,
    windowRms: winLine,
    wavPath,
  }));
  if (!summary.pass) process.exit(1);
}

main().catch(err => { console.error(err); process.exit(1); });
