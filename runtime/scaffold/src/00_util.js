// Cinema Foundry v4 Core Math, Deterministic PRNG, Easing & Noise Utilities (00_util.js)
(function (G) {
  "use strict";

  const clamp = (x, a = 0, b = 1) => (x < a ? a : x > b ? b : x);
  const lerp = (a, b, t) => a + (b - a) * t;
  const invLerp = (a, b, v) => (a === b ? 0 : clamp((v - a) / (b - a), 0, 1));
  const remap = (a, b, c, d, v) => lerp(c, d, invLerp(a, b, v));
  const smoothstep = (e0, e1, x) => {
    const t = clamp((x - e0) / (e1 - e0), 0, 1);
    return t * t * (3 - 2 * t);
  };
  const smootherstep = (e0, e1, x) => {
    const t = clamp((x - e0) / (e1 - e0), 0, 1);
    return t * t * t * (t * (t * 6 - 15) + 10);
  };

  const ease = {
    linear: t => t,
    inQuad: t => t * t,
    outQuad: t => 1 - (1 - t) * (1 - t),
    inOutQuad: t => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2),
    inCubic: t => t * t * t,
    outCubic: t => 1 - Math.pow(1 - t, 3),
    inOutCubic: t => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2),
    inOutSine: t => -(Math.cos(Math.PI * t) - 1) / 2,
    outExpo: t => (t === 1 ? 1 : 1 - Math.pow(2, -10 * t)),
    inExpo: t => (t === 0 ? 0 : Math.pow(2, 10 * t - 10)),
    outQuart: t => 1 - Math.pow(1 - t, 4),
    inOutQuart: t => (t < 0.5 ? 8 * t * t * t * t : 1 - Math.pow(-2 * t + 2, 4) / 2),
  };

  // Safe fractional power guarding against negative floating-point dust producing NaN.
  const safePow = (base, exp) => Math.pow(Math.max(0, base), exp);

  function rng(seed = 1337) {
    let a = seed >>> 0;
    return function () {
      a |= 0; a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function hash2(x, y) {
    const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453123;
    return s - Math.floor(s);
  }
  function noise2(x, y) {
    const ix = Math.floor(x), iy = Math.floor(y);
    const fx = x - ix, fy = y - iy;
    const ux = fx * fx * (3 - 2 * fx), uy = fy * fy * (3 - 2 * fy);
    const a = hash2(ix, iy), b = hash2(ix + 1, iy);
    const c = hash2(ix, iy + 1), d = hash2(ix + 1, iy + 1);
    return lerp(lerp(a, b, ux), lerp(c, d, ux), uy);
  }
  function fbm2(x, y, oct = 4) {
    let v = 0, amp = 0.5, freq = 1;
    for (let i = 0; i < oct; i++) {
      v += amp * noise2(x * freq, y * freq);
      freq *= 2.02;
      amp *= 0.5;
    }
    return v;
  }

  function fmtTime(sec) {
    const s = Math.max(0, Math.floor(sec));
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${m}:${String(r).padStart(2, "0")}`;
  }

  function findShot(shots, t) {
    if (!shots || shots.length === 0) {
      return { index: -1, shot: null, u: 0, localT: t };
    }
    for (let i = 0; i < shots.length; i++) {
      const sh = shots[i];
      if (t >= sh.start && t < sh.end) {
        const span = Math.max(1e-5, sh.end - sh.start);
        const u = clamp((t - sh.start) / span, 0, 1);
        const rate = sh.rate !== undefined ? Number(sh.rate) : 1.0;
        const base = sh.localStart !== undefined ? Number(sh.localStart) : 0.0;
        return { index: i, shot: sh, u, localT: base + (t - sh.start) * rate, shotElapsed: t - sh.start };
      }
    }
    const last = shots[shots.length - 1];
    const span = Math.max(0, last.end - last.start);
    const rate = last.rate !== undefined ? Number(last.rate) : 1.0;
    const base = last.localStart !== undefined ? Number(last.localStart) : 0.0;
    return { index: shots.length - 1, shot: last, u: 1, localT: base + span * rate, shotElapsed: span };
  }

  function sampleTrack(keys, t) {
    if (!keys || keys.length === 0) return 0;
    if (t <= keys[0].t) return keys[0].v;
    const last = keys[keys.length - 1];
    if (t >= last.t) return last.v;
    for (let i = 0; i < keys.length - 1; i++) {
      const a = keys[i], b = keys[i + 1];
      if (t >= a.t && t <= b.t) {
        let u = invLerp(a.t, b.t, t);
        if (b.ease && ease[b.ease]) u = ease[b.ease](u);
        if (Array.isArray(a.v)) return a.v.map((av, k) => lerp(av, b.v[k], u));
        return lerp(a.v, b.v, u);
      }
    }
    return last.v;
  }

  G.CF = G.CF || {};
  G.CF.util = { clamp, lerp, invLerp, remap, smoothstep, smootherstep, ease, safePow, rng, hash2, noise2, fbm2, fmtTime, findShot, sampleTrack };
})(window);
