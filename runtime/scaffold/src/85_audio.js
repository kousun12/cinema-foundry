// Cinema Foundry v4 Hybrid Audio Engine (85_audio.js)
// Combines embedded compressed MP3/WAV data URIs (music + sliced/overlapping multi-voice VO)
// with measured MP3 encoder lead-in padding trim AND deterministic procedural WebAudio foley/risers.
// Shared scheduler drives both live AudioContext playback and OfflineAudioContext QA/MP4 export.
(function (G) {
  "use strict";
  const U = G.CF.util;

  let ctx = null;
  let master = null;
  let muted = false;
  let scheduled = [];
  let customFoley = null;
  const decodedCache = new WeakMap(); // BaseAudioContext -> Map<assetKey, AudioBuffer>

  function dataUriToArrayBuffer(uri) {
    const comma = uri.indexOf(",");
    const b64 = comma >= 0 ? uri.slice(comma + 1) : uri;
    const bin = atob(b64);
    const len = bin.length;
    const bytes = new Uint8Array(len);
    for (let i = 0; i < len; i++) bytes[i] = bin.charCodeAt(i);
    return bytes.buffer;
  }

  function getAudioAssets() {
    const assets = G.__ASSETS__ || {};
    return assets.audio || {};
  }

  async function decodeAsset(audioCtx, key) {
    let map = decodedCache.get(audioCtx);
    if (!map) {
      map = new Map();
      decodedCache.set(audioCtx, map);
    }
    if (map.has(key)) return map.get(key);
    const entry = getAudioAssets()[key];
    if (!entry) return null;
    const uri = typeof entry === "string" ? entry : entry.dataUri;
    if (!uri) return null;
    const ab = dataUriToArrayBuffer(uri);
    const decoded = await audioCtx.decodeAudioData(ab.slice(0));
    map.set(key, decoded);
    return decoded;
  }

  async function prepareAll(audioCtx) {
    const audioMap = getAudioAssets();
    const keys = Object.keys(audioMap);
    for (const k of keys) {
      await decodeAsset(audioCtx, k);
    }
  }

  function scheduleClip(audioCtx, dest, buf, clip, startOffset, defaultPadSec) {
    const now = audioCtx.currentTime;
    const at = Number(clip.at ?? clip.start ?? 0);
    const pad = clip.trimPadding === false ? 0 : Number(clip.paddingSec ?? defaultPadSec ?? 0);
    const srcStart = Math.max(0, Number(clip.srcStart ?? 0) + pad);
    const rawDur = clip.duration !== undefined
      ? Number(clip.duration)
      : (clip.srcEnd !== undefined ? Math.max(0, Number(clip.srcEnd) + pad - srcStart) : Math.max(0, buf.duration - srcStart));
    const clipEnd = at + rawDur;
    if (rawDur <= 0.002 || clipEnd <= startOffset) return [];

    const skip = Math.max(0, startOffset - at);
    const playAt = now + Math.max(0, at - startOffset);
    const offset = srcStart + skip;
    const playDur = Math.max(0, Math.min(rawDur - skip, buf.duration - offset));
    if (playDur <= 0.002) return [];

    const src = audioCtx.createBufferSource();
    src.buffer = buf;
    if (clip.rate && clip.rate > 0) src.playbackRate.setValueAtTime(Number(clip.rate), playAt);

    const g = audioCtx.createGain();
    const gainVal = Number(clip.gain ?? 1.0);
    const fadeIn = Math.max(0.002, Number(clip.fadeIn ?? 0.008));
    const fadeOut = Math.max(0.002, Number(clip.fadeOut ?? 0.012));

    if (skip === 0 && fadeIn > 0.001) {
      g.gain.setValueAtTime(0.0001, playAt);
      g.gain.linearRampToValueAtTime(gainVal, playAt + Math.min(fadeIn, playDur * 0.45));
    } else {
      g.gain.setValueAtTime(gainVal, playAt);
    }
    if (fadeOut > 0.001) {
      const foStart = playAt + Math.max(0, playDur - Math.min(fadeOut, playDur * 0.45));
      g.gain.setValueAtTime(gainVal, foStart);
      g.gain.linearRampToValueAtTime(0.0001, playAt + playDur);
    }

    // Optional automated ducking envelopes [{ start, end, gain, ramp }]
    if (Array.isArray(clip.ducks)) {
      for (const dk of clip.ducks) {
        const ds = Number(dk.start) - startOffset;
        const de = Number(dk.end) - startOffset;
        const ramp = Number(dk.ramp ?? 0.08);
        const dg = gainVal * U.clamp(Number(dk.gain ?? 0.38), 0.01, 1.0);
        if (de <= 0 || ds >= playDur + (playAt - now)) continue;
        const tA = Math.max(playAt, now + ds);
        const tB = Math.min(playAt + playDur, now + de);
        g.gain.setValueAtTime(gainVal, Math.max(playAt, tA - ramp));
        g.gain.linearRampToValueAtTime(dg, tA);
        g.gain.setValueAtTime(dg, tB);
        g.gain.linearRampToValueAtTime(gainVal, Math.min(playAt + playDur, tB + ramp));
      }
    }

    let tail = src;
    if (clip.highpass) {
      const hp = audioCtx.createBiquadFilter();
      hp.type = "highpass";
      hp.frequency.setValueAtTime(Number(clip.highpass), playAt);
      tail.connect(hp);
      tail = hp;
    }
    if (clip.lowpass) {
      const lp = audioCtx.createBiquadFilter();
      lp.type = "lowpass";
      lp.frequency.setValueAtTime(Number(clip.lowpass), playAt);
      tail.connect(lp);
      tail = lp;
    }
    if (clip.pan !== undefined && typeof audioCtx.createStereoPanner === "function") {
      const pan = audioCtx.createStereoPanner();
      pan.pan.setValueAtTime(U.clamp(Number(clip.pan), -1, 1), playAt);
      tail.connect(pan);
      tail = pan;
    }
    tail.connect(g);
    g.connect(dest);
    src.start(playAt, offset, playDur);
    src.stop(playAt + playDur + 0.02);
    return [src, g];
  }

  function scheduleFallbackDrone(audioCtx, dest, duration, startOffset) {
    const nodes = [];
    const now = audioCtx.currentTime;
    const rem = Math.max(0.1, duration - startOffset);
    const g = audioCtx.createGain();
    g.gain.setValueAtTime(0.0001, now);
    g.gain.linearRampToValueAtTime(0.10, now + Math.min(1.2, rem * 0.25));
    g.gain.setValueAtTime(0.10, now + Math.max(0.05, rem - 1.5));
    g.gain.linearRampToValueAtTime(0.0001, now + rem);
    const flt = audioCtx.createBiquadFilter();
    flt.type = "lowpass";
    flt.frequency.setValueAtTime(420, now);
    for (const det of [-5, 0, 5]) {
      const osc = audioCtx.createOscillator();
      osc.type = det === 0 ? "triangle" : "sine";
      osc.frequency.setValueAtTime(73.42, now);
      osc.detune.setValueAtTime(det, now);
      osc.connect(flt);
      osc.start(now);
      osc.stop(now + rem + 0.05);
      nodes.push(osc);
    }
    flt.connect(g);
    g.connect(dest);
    return nodes;
  }

  async function scheduleProgram(audioCtx, dest, duration, startOffset = 0) {
    const nodes = [];
    await prepareAll(audioCtx);
    const edit = G.CF.edit || {};
    const assets = getAudioAssets();
    // Measured on Chromium headless: decodeAudioData strips LAME/Xing MP3 priming automatically
    // (+0.04 ms drift at 24/48 kHz), so defaultPad stays 0 unless a headerless clip sets paddingSec explicitly.
    const defaultPad = 0;
    const tracks = Array.isArray(edit.audioTracks) ? edit.audioTracks : [];
    const slices = Array.isArray(edit.audioSlices) ? edit.audioSlices : [];
    const cutCues = [];
    for (const c of edit.cuts || []) {
      for (const ac of c.audioCues || []) {
        if (ac.asset) cutCues.push(Object.assign({ at: c.start + Number(ac.offset || 0) }, ac));
      }
    }
    const allClips = tracks.concat(slices, cutCues);
    let playedEmbedded = 0;
    for (const clip of allClips) {
      const entry = assets[clip.asset];
      const clipPad = entry && typeof entry === "object" && entry.paddingSec !== undefined ? entry.paddingSec : defaultPad;
      const buf = await decodeAsset(audioCtx, clip.asset);
      if (buf) {
        playedEmbedded++;
        nodes.push(...scheduleClip(audioCtx, dest, buf, clip, startOffset, clipPad));
      }
    }
    if (typeof customFoley === "function") {
      const extra = await customFoley(audioCtx, dest, duration, startOffset);
      if (Array.isArray(extra)) nodes.push(...extra);
    } else if (playedEmbedded === 0) {
      nodes.push(...scheduleFallbackDrone(audioCtx, dest, duration, startOffset));
    }
    return nodes;
  }

  function ensureContext() {
    if (!ctx) {
      const AC = G.AudioContext || G.webkitAudioContext;
      if (!AC) return null;
      ctx = new AC();
      const comp = ctx.createDynamicsCompressor();
      comp.threshold.value = -2.0;
      comp.knee.value = 6.0;
      comp.ratio.value = 4.0;
      master = ctx.createGain();
      master.gain.value = muted ? 0 : 0.9;
      master.connect(comp);
      comp.connect(ctx.destination);
    }
    return ctx;
  }

  function stopLive() {
    for (const n of scheduled) {
      try { if (n.stop) n.stop(); } catch (_) {}
      try { if (n.disconnect) n.disconnect(); } catch (_) {}
    }
    scheduled = [];
  }

  async function playFrom(t, duration) {
    const c = ensureContext();
    if (!c) return;
    if (c.state === "suspended") await c.resume();
    stopLive();
    scheduled = await scheduleProgram(c, master, duration, t);
  }

  function pause() { stopLive(); }

  function setMuted(m) {
    muted = !!m;
    if (master && ctx) master.gain.setValueAtTime(muted ? 0 : 0.9, ctx.currentTime);
  }

  function setFoleyScheduler(fn) { customFoley = fn; }

  async function renderOffline(duration, sampleRate = 24000) {
    const OAC = G.OfflineAudioContext || G.webkitOfflineAudioContext;
    if (!OAC) return null;
    const len = Math.max(1, Math.ceil(duration * sampleRate));
    const off = new OAC(2, len, sampleRate);
    const comp = off.createDynamicsCompressor();
    comp.threshold.value = -2.0;
    comp.knee.value = 6.0;
    comp.ratio.value = 4.0;
    const out = off.createGain();
    out.gain.value = 0.9;
    out.connect(comp);
    comp.connect(off.destination);
    await scheduleProgram(off, out, duration, 0);
    const buf = await off.startRendering();
    return {
      sampleRate,
      left: buf.getChannelData(0),
      right: buf.numberOfChannels > 1 ? buf.getChannelData(1) : buf.getChannelData(0),
    };
  }

  G.CF = G.CF || {};
  G.CF.audio = {
    playFrom,
    pause,
    setMuted,
    isMuted: () => muted,
    setFoleyScheduler,
    renderOffline,
    scheduleProgram,
    decodeAsset,
    prepareAll,
  };
})(window);
