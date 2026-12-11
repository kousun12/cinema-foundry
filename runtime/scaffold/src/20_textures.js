// Cinema Foundry v4 Procedural 2D Texture Helpers & Embedded Asset Loader (20_textures.js)
(function (G) {
  "use strict";
  const U = G.CF.util;

  function makeCanvas(w, h) {
    const c = document.createElement("canvas");
    c.width = w; c.height = h;
    return c;
  }

  function createNoiseTexture(size = 256, seed = 7, opts = {}) {
    const c = makeCanvas(size, size);
    const ctx = c.getContext("2d");
    const img = ctx.createImageData(size, size);
    const d = img.data;
    const scale = opts.scale || 6;
    const oct = opts.octaves || 4;
    const tint = opts.tint || [255, 255, 255];
    const contrast = opts.contrast || 1.0;
    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) {
        const n = U.fbm2((x / size) * scale + seed * 13.7, (y / size) * scale + seed * 7.3, oct);
        const v = U.clamp((n - 0.5) * contrast + 0.5, 0, 1);
        const idx = (y * size + x) * 4;
        d[idx] = Math.round(v * tint[0]);
        d[idx + 1] = Math.round(v * tint[1]);
        d[idx + 2] = Math.round(v * tint[2]);
        d[idx + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);
    return c;
  }

  function createGrainCanvas(w = 512, h = 512, seed = 42, opts = {}) {
    const c = makeCanvas(w, h);
    const ctx = c.getContext("2d");
    const r = U.rng(seed);
    ctx.fillStyle = opts.base || "#808080";
    ctx.fillRect(0, 0, w, h);
    const strokes = opts.strokes || 1200;
    for (let i = 0; i < strokes; i++) {
      const x = r() * w, y = r() * h;
      const len = (opts.minLen || 12) + r() * (opts.maxLen || 60);
      const ang = (opts.angle || 0) + (r() - 0.5) * (opts.spread || 0.25);
      const alpha = (opts.alpha || 0.06) * (0.4 + r() * 0.8);
      ctx.strokeStyle = r() > 0.5 ? `rgba(255,255,255,${alpha})` : `rgba(0,0,0,${alpha})`;
      ctx.lineWidth = 0.5 + r() * 1.5;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(x + Math.cos(ang) * len, y + Math.sin(ang) * len);
      ctx.stroke();
    }
    return c;
  }

  function drawFilmFinish2D(ctx, w, h, t, opts = {}) {
    const vignette = opts.vignette ?? 0.0;
    const letterbox = opts.letterbox ?? 0.0;
    const fade = opts.fade ?? 1.0;
    if (vignette > 0) {
      const g = ctx.createRadialGradient(w * 0.5, h * 0.5, Math.min(w, h) * 0.35, w * 0.5, h * 0.5, Math.max(w, h) * 0.72);
      g.addColorStop(0, "rgba(0,0,0,0)");
      g.addColorStop(1, `rgba(0,0,0,${vignette})`);
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, w, h);
    }
    if (letterbox > 0) {
      const bar = Math.round(h * letterbox);
      ctx.fillStyle = "#040406";
      ctx.fillRect(0, 0, w, bar);
      ctx.fillRect(0, h - bar, w, bar);
    }
    if (fade < 0.999) {
      ctx.fillStyle = `rgba(4,5,8,${U.clamp(1 - fade, 0, 1).toFixed(4)})`;
      ctx.fillRect(0, 0, w, h);
    }
  }

  const _imgCache = new Map();
  function loadImageAsset(key) {
    if (_imgCache.has(key)) return _imgCache.get(key);
    const entry = (G.__ASSETS__?.images || {})[key];
    const uri = typeof entry === "string" ? entry : entry?.dataUri;
    if (!uri) return Promise.resolve(null);
    const p = new Promise((resolve, reject) => {
      const im = new Image();
      im.onload = () => resolve(im);
      im.onerror = reject;
      im.src = uri;
    });
    _imgCache.set(key, p);
    return p;
  }

  async function preloadAllImages() {
    const keys = Object.keys(G.__ASSETS__?.images || {});
    const map = {};
    for (const k of keys) map[k] = await loadImageAsset(k);
    return map;
  }

  function textureFromImage(im, opts = {}) {
    if (!G.THREE || !im) return null;
    const tex = new G.THREE.Texture(im);
    tex.colorSpace = opts.linear ? G.THREE.NoColorSpace : G.THREE.SRGBColorSpace;
    tex.wrapS = tex.wrapT = opts.clamp ? G.THREE.ClampToEdgeWrapping : G.THREE.RepeatWrapping;
    if (opts.repeat) {
      const r = Array.isArray(opts.repeat) ? opts.repeat : [opts.repeat, opts.repeat];
      tex.repeat.set(r[0], r[1]);
    }
    tex.flipY = opts.flipY !== undefined ? opts.flipY : true;
    tex.needsUpdate = true;
    return tex;
  }

  G.CF = G.CF || {};
  G.CF.tex = { makeCanvas, createNoiseTexture, createGrainCanvas, drawFilmFinish2D, loadImageAsset, preloadAllImages, textureFromImage };
})(window);
