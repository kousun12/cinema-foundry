// Physically-based MeshPhysicalMaterial presets with lazy deterministic procedural micro-maps.
import * as THREE from "three";

export const MATERIAL_PRESETS = {
  plaster:       { color: "#d6cab8", roughness: 0.88, metalness: 0.0,  bumpScale: 0.028, scale: 6,  contrast: 1.4 },
  concrete:      { color: "#7f8285", roughness: 0.86, metalness: 0.02, bumpScale: 0.048, scale: 9,  contrast: 1.65 },
  travertine:    { color: "#cbbca4", roughness: 0.72, metalness: 0.0,  bumpScale: 0.034, scale: 11, contrast: 1.5, grain: true, angle: 0.02 },
  stone:         { color: "#686a6e", roughness: 0.82, metalness: 0.04, bumpScale: 0.055, scale: 7,  contrast: 1.6 },
  wood:          { color: "#6e4e35", roughness: 0.62, metalness: 0.0,  bumpScale: 0.036, scale: 12, contrast: 1.45, grain: true },
  smokedOak:     { color: "#2c221b", roughness: 0.56, metalness: 0.02, bumpScale: 0.032, scale: 14, contrast: 1.5, grain: true, clearcoat: 0.18, clearcoatRoughness: 0.42 },
  lacquer:       { color: "#1c1e24", roughness: 0.22, metalness: 0.06, bumpScale: 0.006, scale: 6,  contrast: 1.12, clearcoat: 0.88, clearcoatRoughness: 0.1 },
  porcelain:     { color: "#ece7dc", roughness: 0.24, metalness: 0.0,  bumpScale: 0.007, scale: 5,  contrast: 1.1, clearcoat: 0.82, clearcoatRoughness: 0.14 },
  ceramic:       { color: "#d7cfc2", roughness: 0.28, metalness: 0.04, bumpScale: 0.012, scale: 7,  contrast: 1.2, clearcoat: 0.78, clearcoatRoughness: 0.18 },
  clay:          { color: "#b67c5c", roughness: 0.84, metalness: 0.0,  bumpScale: 0.03,  scale: 8,  contrast: 1.4 },
  cloth:         { color: "#4e535d", roughness: 0.92, metalness: 0.0,  bumpScale: 0.024, scale: 18, contrast: 1.3, sheen: 0.55, sheenRoughness: 0.62 },
  velvet:        { color: "#3d1620", roughness: 0.94, metalness: 0.0,  bumpScale: 0.018, scale: 22, contrast: 1.2, sheen: 0.95, sheenRoughness: 0.38 },
  paper:         { color: "#ede6d6", roughness: 0.94, metalness: 0.0,  bumpScale: 0.016, scale: 15, contrast: 1.22 },
  brushedMetal:  { color: "#b4bac2", roughness: 0.32, metalness: 0.94, bumpScale: 0.018, scale: 16, contrast: 1.4, grain: true, anisotropy: 0.45 },
  brass:         { color: "#c9a059", roughness: 0.30, metalness: 0.92, bumpScale: 0.018, scale: 11, contrast: 1.32, grain: true },
  bronze:        { color: "#6b533b", roughness: 0.40, metalness: 0.88, bumpScale: 0.026, scale: 10, contrast: 1.42 },
  copper:        { color: "#c47451", roughness: 0.32, metalness: 0.92, bumpScale: 0.020, scale: 10, contrast: 1.35 },
  verdigris:     { color: "#4f7c72", roughness: 0.68, metalness: 0.34, bumpScale: 0.038, scale: 9,  contrast: 1.55 },
  wetAsphalt:    { color: "#1c1f24", roughness: 0.28, metalness: 0.06, bumpScale: 0.042, scale: 16, contrast: 1.75, clearcoat: 0.62, clearcoatRoughness: 0.22 },
  glass:         { color: "#eef6fa", roughness: 0.06, metalness: 0.0,  bumpScale: 0.002, scale: 4,  contrast: 1.05, transmission: 0.9, thickness: 0.65, ior: 1.52 },
  frostedGlass:  { color: "#dde6ec", roughness: 0.32, metalness: 0.0,  bumpScale: 0.008, scale: 14, contrast: 1.18, transmission: 0.78, thickness: 0.8, ior: 1.48 },
  iridescent:    { color: "#272c38", roughness: 0.20, metalness: 0.86, bumpScale: 0.009, scale: 8,  contrast: 1.2, iridescence: 0.9, iridescenceIOR: 1.38 },
};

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
  return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
}
function fbm2(x, y, oct = 4) {
  let v = 0, amp = 0.5, freq = 1;
  for (let i = 0; i < oct; i++) {
    v += amp * noise2(x * freq, y * freq);
    freq *= 2.03;
    amp *= 0.5;
  }
  return v;
}
function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const _cache = new Map();

function buildProceduralCanvas(size, seed, p) {
  const texHelper = typeof window !== "undefined" ? window.CF?.tex : null;
  if (texHelper) {
    return p.grain
      ? texHelper.createGrainCanvas(size, size, seed, { base: "#888888", strokes: 1500, minLen: 20, maxLen: 96, angle: p.angle || 0, spread: 0.1, alpha: 0.085 })
      : texHelper.createNoiseTexture(size, seed, { scale: p.scale || 8, octaves: 4, contrast: p.contrast || 1.35 });
  }
  const c = document.createElement("canvas");
  c.width = size; c.height = size;
  const ctx = c.getContext("2d");
  if (p.grain) {
    const r = mulberry32(seed);
    ctx.fillStyle = "#888888";
    ctx.fillRect(0, 0, size, size);
    for (let i = 0; i < 1500; i++) {
      const x = r() * size, y = r() * size;
      const len = 20 + r() * 96;
      const ang = (p.angle || 0) + (r() - 0.5) * 0.1;
      const a = 0.085 * (0.4 + r() * 0.8);
      ctx.strokeStyle = r() > 0.5 ? `rgba(255,255,255,${a})` : `rgba(0,0,0,${a})`;
      ctx.lineWidth = 0.5 + r() * 1.4;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(x + Math.cos(ang) * len, y + Math.sin(ang) * len);
      ctx.stroke();
    }
  } else {
    const img = ctx.createImageData(size, size);
    const d = img.data;
    const sc = p.scale || 8, ct = p.contrast || 1.35;
    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) {
        const n = fbm2((x / size) * sc + seed * 13.7, (y / size) * sc + seed * 7.3, 4);
        const v = Math.max(0, Math.min(1, (n - 0.5) * ct + 0.5));
        const idx = (y * size + x) * 4;
        d[idx] = d[idx + 1] = d[idx + 2] = Math.round(v * 255);
        d[idx + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);
  }
  return c;
}

function getCachedMap(key, size, seed, p, repeat) {
  if (_cache.has(key)) return _cache.get(key);
  const c = buildProceduralCanvas(size, seed, p);
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  const rx = Array.isArray(repeat) ? repeat[0] : repeat;
  const ry = Array.isArray(repeat) ? repeat[1] : repeat;
  tex.repeat.set(rx, ry);
  tex.needsUpdate = true;
  _cache.set(key, tex);
  return tex;
}

export function createPBRMaterial(preset = "plaster", opts = {}) {
  const p = MATERIAL_PRESETS[preset] || MATERIAL_PRESETS.plaster;
  const seed = opts.seed ?? 17;
  const repeat = opts.repeat ?? 2;
  const size = opts.texSize ?? 256;
  const key = `${preset}:${seed}:${size}:${JSON.stringify(repeat)}`;
  const micro = opts.noProceduralMap ? null : getCachedMap(key, size, seed, p, repeat);

  const params = {
    color: new THREE.Color(opts.color ?? p.color),
    roughness: opts.roughness ?? p.roughness,
    metalness: opts.metalness ?? p.metalness,
    side: opts.doubleSide ? THREE.DoubleSide : THREE.FrontSide,
    envMapIntensity: opts.envMapIntensity ?? 1.0,
  };
  if (micro && !opts.bumpMap && !opts.normalMap) {
    params.bumpMap = micro;
    params.bumpScale = opts.bumpScale ?? p.bumpScale;
  }
  if (micro && !opts.roughnessMap) {
    params.roughnessMap = micro;
  }
  for (const k of [
    "map", "normalMap", "bumpMap", "bumpScale", "roughnessMap", "metalnessMap",
    "aoMap", "aoMapIntensity", "alphaMap", "transparent", "opacity", "depthWrite",
    "clearcoat", "clearcoatRoughness", "sheen", "sheenRoughness", "transmission",
    "thickness", "ior", "iridescence", "iridescenceIOR", "anisotropy",
    "anisotropyRotation", "wireframe", "flatShading",
  ]) {
    if (opts[k] !== undefined) params[k] = opts[k];
    else if (p[k] !== undefined) params[k] = p[k];
  }
  if (opts.sheenColor) params.sheenColor = new THREE.Color(opts.sheenColor);
  if (opts.attenuationColor) params.attenuationColor = new THREE.Color(opts.attenuationColor);
  if (opts.attenuationDistance !== undefined) params.attenuationDistance = opts.attenuationDistance;
  if (opts.emissive) {
    params.emissive = new THREE.Color(opts.emissive);
    params.emissiveIntensity = opts.emissiveIntensity ?? 1.0;
  }
  if (params.normalMap && opts.normalScale !== undefined) {
    const s = Array.isArray(opts.normalScale) ? opts.normalScale : [opts.normalScale, opts.normalScale];
    params.normalScale = new THREE.Vector2(s[0], s[1]);
  }
  return new THREE.MeshPhysicalMaterial(params);
}
