// Cinema Foundry v4 Beat, Onset, RMS & Word-Timestamp Bus (06_bus.js)
// Reads Stage 4 locked audio_grid.json (injected at G.__AUDIO_GRID__) when present so
// generated music (elevenlabs/music-v2.5) and multi-voice VO lock precisely to visuals;
// falls back gracefully to a constant-BPM clock when audio_grid.json has no detected beats.
(function (G) {
  "use strict";
  const U = G.CF.util;

  function pulseAt(t, t0, decaySec = 0.35, attackSec = 0.015) {
    const dt = t - t0;
    if (dt < 0 || dt > decaySec + attackSec) return 0;
    if (dt < attackSec) return dt / Math.max(1e-5, attackSec);
    const u = (dt - attackSec) / Math.max(1e-5, decaySec);
    return U.safePow(1 - U.clamp(u, 0, 1), 2.4);
  }

  function createBus(opts = {}) {
    const grid = opts.grid || G.__AUDIO_GRID__ || {};
    const bpm = Number(opts.bpm || grid.bpm) || 96;
    const spb = 60 / bpm;
    const beatsPerBar = Number(opts.beatsPerBar || grid.beats_per_bar) || 4;
    const beats = Array.isArray(grid.beats) ? grid.beats : [];
    const downbeats = Array.isArray(grid.downbeats) ? grid.downbeats : [];
    const onsets = Array.isArray(grid.onsets) ? grid.onsets : [];
    const drops = Array.isArray(grid.rms_drops) ? grid.rms_drops : [];
    const rmsEnv = grid.rms_envelope || null; // { hop_sec, values: [...] }
    const words = Array.isArray(grid.words) ? grid.words : [];
    const cues = [];

    function addCue(t, type, intensity = 1.0, tag = "", meta = null) {
      cues.push({ t: Number(t), type, intensity, tag, meta });
    }

    function nearestPulse(arr, t, decaySec = 0.28, attackSec = 0.012) {
      let best = 0;
      for (let i = 0; i < arr.length; i++) {
        const item = arr[i];
        const t0 = typeof item === "number" ? item : Number(item.t || 0);
        if (t0 > t + attackSec) break;
        const w = typeof item === "number" ? 1.0 : Number(item.strength ?? 1.0);
        const p = pulseAt(t, t0, decaySec, attackSec) * w;
        if (p > best) best = p;
      }
      return U.clamp(best, 0, 1.5);
    }

    function rmsAt(t) {
      if (!rmsEnv || !Array.isArray(rmsEnv.values) || rmsEnv.values.length === 0) return 0;
      const hop = Number(rmsEnv.hop_sec) || 0.05;
      const pos = U.clamp(t / hop, 0, rmsEnv.values.length - 1);
      const i0 = Math.floor(pos);
      const i1 = Math.min(rmsEnv.values.length - 1, i0 + 1);
      return U.lerp(rmsEnv.values[i0], rmsEnv.values[i1], pos - i0);
    }

    function activeWords(t, speaker = null) {
      const hit = [];
      for (let i = 0; i < words.length; i++) {
        const w = words[i];
        if (speaker && w.speaker !== speaker) continue;
        if (t >= w.start && t <= w.end) hit.push(w);
      }
      return hit;
    }

    function wordPulse(t, speaker = null, decaySec = 0.22) {
      let best = 0;
      for (let i = 0; i < words.length; i++) {
        const w = words[i];
        if (speaker && w.speaker !== speaker) continue;
        const p = pulseAt(t, w.start, decaySec, 0.01);
        if (p > best) best = p;
      }
      return best;
    }

    function sample(t) {
      const tt = Math.max(0, t);
      if (beats.length >= 2) {
        let idx = 0;
        while (idx + 1 < beats.length && beats[idx + 1] <= tt) idx++;
        const b0 = beats[idx];
        const b1 = idx + 1 < beats.length ? beats[idx + 1] : b0 + spb;
        const beatFrac = U.clamp((tt - b0) / Math.max(1e-4, b1 - b0), 0, 1);
        const beatPulse = nearestPulse(beats, tt, 0.30);
        const barPulse = downbeats.length ? nearestPulse(downbeats, tt, 0.48) : (idx % beatsPerBar === 0 ? beatPulse : 0);
        const onsetPulse = onsets.length ? nearestPulse(onsets, tt, 0.20) : beatPulse;
        const dropPulse = drops.length ? nearestPulse(drops, tt, 0.55) : 0;
        return {
          bpm, spb, beatsPerBar,
          beatF: idx + beatFrac, beatIndex: idx, beatFrac,
          barIndex: Math.floor(idx / beatsPerBar), beatInBar: idx % beatsPerBar,
          beatPulse, barPulse, onsetPulse, dropPulse,
          rms: rmsAt(tt),
          fromGrid: true,
        };
      }
      const beatF = tt / spb;
      const beatIndex = Math.floor(beatF);
      const beatFrac = beatF - beatIndex;
      const barIndex = Math.floor(beatIndex / beatsPerBar);
      const beatInBar = beatIndex % beatsPerBar;
      const beatPulse = U.safePow(1 - beatFrac, 3.2);
      const barPulse = beatInBar === 0 ? U.safePow(1 - beatFrac, 2.4) : 0;
      return {
        bpm, spb, beatsPerBar,
        beatF, beatIndex, beatFrac, barIndex, beatInBar,
        beatPulse, barPulse,
        onsetPulse: onsets.length ? nearestPulse(onsets, tt, 0.20) : beatPulse,
        dropPulse: drops.length ? nearestPulse(drops, tt, 0.55) : 0,
        rms: rmsAt(tt),
        fromGrid: false,
      };
    }

    function energy(t, type, decaySec = 0.65) {
      let acc = 0;
      for (let i = 0; i < cues.length; i++) {
        const c = cues[i];
        if (type && c.type !== type) continue;
        acc += c.intensity * pulseAt(t, c.t, decaySec);
      }
      return U.clamp(acc, 0, 1.5);
    }

    return {
      grid, bpm, spb, beatsPerBar, beats, downbeats, onsets, drops, words, cues,
      mp3PaddingSec: Number(grid.mp3_padding_sec) || 0,
      addCue, pulseAt, sample, energy, rmsAt, activeWords, wordPulse,
    };
  }

  G.CF = G.CF || {};
  G.CF.bus = { createBus, pulseAt };
})(window);
