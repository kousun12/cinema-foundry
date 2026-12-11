#!/usr/bin/env node
/**
 * Verifies OfflineAudioContext.decodeAudioData determinism & measured impulse onset timing
 * on an embedded MP3 data URI in headless Chromium (Slice 1 audio-contract gate).
 */
import fs from "node:fs";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";

const require = createRequire("/opt/cinema-foundry/package.json");
const { chromium } = require("playwright");

async function main() {
  const wav = "/tmp/cf_sync_impulse.wav";
  const mp3 = "/tmp/cf_sync_impulse.mp3";
  // Synthesize deterministic 1.0s audio with sharp 1 kHz burst at exactly t = 0.250s
  execFileSync("python3", ["-c", `
import wave, numpy as np
sr = 44100
y = np.zeros(sr, dtype=np.float32)
i0 = int(0.250 * sr)
t = np.arange(882, dtype=np.float32) / sr
y[i0:i0+882] = 0.9 * np.sin(2 * np.pi * 1000 * t)
with wave.open("${wav}", "wb") as wf:
    wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
    wf.writeframes((y * 32767).astype("<i2").tobytes())
`]);
  execFileSync("ffmpeg", ["-y", "-v", "error", "-i", wav, "-codec:a", "libmp3lame", "-b:a", "128k", mp3]);
  const b64 = fs.readFileSync(mp3).toString("base64");
  const ffprobeStart = Number(execFileSync("ffprobe", ["-v", "error", "-show_entries", "stream=start_time", "-of", "default=nw=1:nk=1", mp3], { encoding: "utf8" }).trim() || 0);

  const browser = await chromium.launch({ headless: true, args: ["--no-sandbox", "--autoplay-policy=no-user-gesture-required"] });
  const page = await browser.newPage();
  const res = await page.evaluate(async (mp3B64) => {
    function toAB(s) {
      const bin = atob(s);
      const u = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
      return u.buffer;
    }
    async function runOnce(sr) {
      const off = new OfflineAudioContext(1, sr, sr);
      const buf = await off.decodeAudioData(toAB(mp3B64));
      const src = off.createBufferSource();
      src.buffer = buf;
      src.connect(off.destination);
      src.start(0);
      const out = await off.startRendering();
      const ch = out.getChannelData(0);
      let firstIdx = -1;
      for (let i = 0; i < ch.length; i++) {
        if (Math.abs(ch[i]) > 0.15) { firstIdx = i; break; }
      }
      return { decodedDuration: Number(buf.duration.toFixed(5)), onsetSec: Number((firstIdx / sr).toFixed(5)), firstSample: firstIdx, checksum: Number(ch.slice(0, sr).reduce((a, b) => a + b * b, 0).toFixed(6)) };
    }
    const r1 = await runOnce(24000);
    const r2 = await runOnce(24000);
    const r48 = await runOnce(48000);
    return {
      repeatExact: r1.firstSample === r2.firstSample && r1.checksum === r2.checksum,
      r1,
      r2,
      r48,
      driftFrom250ms_at24k_ms: Number(((r1.onsetSec - 0.25) * 1000).toFixed(2)),
      driftFrom250ms_at48k_ms: Number(((r48.onsetSec - 0.25) * 1000).toFixed(2)),
    };
  }, b64);
  await browser.close();
  try { fs.unlinkSync(wav); fs.unlinkSync(mp3); } catch (_) {}
  console.log(JSON.stringify({ ok: res.repeatExact, ffprobeStartSec: ffprobeStart, ...res }, null, 2));
  if (!res.repeatExact) process.exit(1);
}

main().catch(e => { console.error(e); process.exit(1); });
