// Cinema Foundry v2 Composable WebGL2 HalfFloatType Post-Processing Stack.
// Five visually calibrated presets switchable cleanly on the cut via edit.json:
//   1. filmic-optical : HDR UnrealBloom + warm film halation + vignette + deterministic grain + lift/gamma/gain
//   2. depth-optic    : filmic-optical + depth-buffer DoF / tilt-shift blur + subtle radial chromatic aberration
//   3. ink-plate      : depth + luminance Sobel ink outlines (>= 2.5 px) + warm paper tooth + graphic tone steps
//   4. print-riso     : 3-plate risograph ink misregistration + subtle angled halftone dot screen
//   5. stark-flash    : high-contrast photocopy threshold / optional inverted flash-card interjection pass
//
// Terminates via THREE.AgXToneMapping + OutputPass so linear -> sRGB encoding is always accurate.
import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";

const MODE_INDEX = {
  "filmic-optical": 0,
  "depth-optic": 1,
  "ink-plate": 2,
  "print-riso": 3,
  "stark-flash": 4,
};

export const POST_PRESETS = {
  "filmic-optical": {
    mode: 0,
    exposure: 1.08,
    bloomStrength: 0.24,
    bloomRadius: 0.42,
    bloomThreshold: 0.88,
    halation: 0.22,
    ca: 0.0008,
    dofAmount: 0.0,
    focusDist: 6.5,
    focusRange: 4.5,
    vignette: 0.34,
    grain: 0.022,
    sat: 1.04,
    lift: [0.0, 0.0, 0.0],
    gamma: [1.0, 1.0, 1.0],
    gain: [1.0, 1.0, 1.0],
    edgeWidth: 2.6,
    paperCol: [0.91, 0.86, 0.76],
    inkCol: [0.09, 0.10, 0.13],
    risoOffset: 2.8,
    risoA: [0.85, 0.22, 0.18],
    risoB: [0.11, 0.34, 0.62],
    risoC: [0.10, 0.10, 0.12],
    threshold: 0.36,
    invert: 0.0,
  },
  "depth-optic": {
    mode: 1,
    exposure: 1.08,
    bloomStrength: 0.28,
    bloomRadius: 0.48,
    bloomThreshold: 0.84,
    halation: 0.28,
    ca: 0.0022,
    dofAmount: 1.0,
    focusDist: 5.5,
    focusRange: 3.2,
    vignette: 0.40,
    grain: 0.026,
    sat: 1.03,
    lift: [0.0, 0.0, 0.004],
    gamma: [1.0, 1.0, 1.0],
    gain: [1.01, 1.0, 0.98],
    edgeWidth: 2.6,
    paperCol: [0.91, 0.86, 0.76],
    inkCol: [0.09, 0.10, 0.13],
    risoOffset: 2.8,
    risoA: [0.85, 0.22, 0.18],
    risoB: [0.11, 0.34, 0.62],
    risoC: [0.10, 0.10, 0.12],
    threshold: 0.36,
    invert: 0.0,
  },
  "ink-plate": {
    mode: 2,
    exposure: 1.12,
    bloomStrength: 0.06,
    bloomRadius: 0.25,
    bloomThreshold: 1.2,
    halation: 0.0,
    ca: 0.0,
    dofAmount: 0.0,
    focusDist: 6.5,
    focusRange: 4.5,
    vignette: 0.26,
    grain: 0.028,
    sat: 0.62,
    lift: [0.0, 0.0, 0.0],
    gamma: [1.0, 1.0, 1.0],
    gain: [1.0, 1.0, 1.0],
    edgeWidth: 2.8,
    paperCol: [0.90, 0.85, 0.75],
    inkCol: [0.06, 0.07, 0.10],
    risoOffset: 2.0,
    risoA: [0.85, 0.22, 0.18],
    risoB: [0.11, 0.34, 0.62],
    risoC: [0.10, 0.10, 0.12],
    threshold: 0.36,
    invert: 0.0,
  },
  "print-riso": {
    mode: 3,
    exposure: 1.14,
    bloomStrength: 0.08,
    bloomRadius: 0.28,
    bloomThreshold: 1.15,
    halation: 0.04,
    ca: 0.0,
    dofAmount: 0.0,
    focusDist: 6.5,
    focusRange: 4.5,
    vignette: 0.22,
    grain: 0.036,
    sat: 1.15,
    lift: [0.0, 0.0, 0.0],
    gamma: [1.0, 1.0, 1.0],
    gain: [1.0, 1.0, 1.0],
    edgeWidth: 2.4,
    paperCol: [0.94, 0.90, 0.82],
    inkCol: [0.08, 0.09, 0.12],
    risoOffset: 3.4,
    risoA: [0.84, 0.18, 0.16],
    risoB: [0.08, 0.32, 0.66],
    risoC: [0.08, 0.09, 0.11],
    threshold: 0.36,
    invert: 0.0,
  },
  "stark-flash": {
    mode: 4,
    exposure: 1.18,
    bloomStrength: 0.14,
    bloomRadius: 0.30,
    bloomThreshold: 0.95,
    halation: 0.0,
    ca: 0.0035,
    dofAmount: 0.0,
    focusDist: 6.5,
    focusRange: 4.5,
    vignette: 0.20,
    grain: 0.055,
    sat: 0.0,
    lift: [0.0, 0.0, 0.0],
    gamma: [1.0, 1.0, 1.0],
    gain: [1.0, 1.0, 1.0],
    edgeWidth: 3.0,
    paperCol: [0.95, 0.94, 0.90],
    inkCol: [0.02, 0.02, 0.025],
    risoOffset: 2.0,
    risoA: [0.92, 0.12, 0.10],
    risoB: [0.06, 0.06, 0.08],
    risoC: [0.02, 0.02, 0.02],
    threshold: 0.30,
    invert: 0.0,
  },
};

const VERT = `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const BLIT_SHADER = {
  uniforms: { tDiffuse: { value: null }, tSrc: { value: null } },
  vertexShader: VERT,
  fragmentShader: `
    precision highp float;
    uniform sampler2D tSrc;
    varying vec2 vUv;
    void main() { gl_FragColor = texture2D(tSrc, vUv); }
  `,
};

// Operates in linear HDR space right after UnrealBloomPass and right before OutputPass (AgX + sRGB).
const LOOK_SHADER = {
  uniforms: {
    tDiffuse: { value: null },
    tRaw: { value: null },
    tDepth: { value: null },
    uRes: { value: new THREE.Vector2(1280, 720) },
    uMode: { value: 0 },
    uTime: { value: 0.0 },
    uNear: { value: 0.1 },
    uFar: { value: 120.0 },
    uHalation: { value: 0.22 },
    uCA: { value: 0.0008 },
    uDofAmount: { value: 0.0 },
    uFocusDist: { value: 6.5 },
    uFocusRange: { value: 4.5 },
    uVignette: { value: 0.34 },
    uGrain: { value: 0.022 },
    uSat: { value: 1.04 },
    uLift: { value: new THREE.Vector3(0, 0, 0) },
    uGamma: { value: new THREE.Vector3(1, 1, 1) },
    uGain: { value: new THREE.Vector3(1, 1, 1) },
    uEdgeWidth: { value: 2.6 },
    uPaperCol: { value: new THREE.Vector3(0.91, 0.86, 0.76) },
    uInkCol: { value: new THREE.Vector3(0.09, 0.10, 0.13) },
    uRisoOffset: { value: 3.0 },
    uRisoA: { value: new THREE.Vector3(0.84, 0.18, 0.16) },
    uRisoB: { value: new THREE.Vector3(0.08, 0.32, 0.66) },
    uRisoC: { value: new THREE.Vector3(0.08, 0.09, 0.11) },
    uThreshold: { value: 0.30 },
    uInvert: { value: 0.0 },
  },
  vertexShader: VERT,
  fragmentShader: `
    precision highp float;
    uniform sampler2D tDiffuse, tRaw, tDepth;
    uniform vec2 uRes;
    uniform float uMode, uTime, uNear, uFar;
    uniform float uHalation, uCA, uDofAmount, uFocusDist, uFocusRange;
    uniform float uVignette, uGrain, uSat;
    uniform vec3 uLift, uGamma, uGain;
    uniform float uEdgeWidth, uRisoOffset, uThreshold, uInvert;
    uniform vec3 uPaperCol, uInkCol, uRisoA, uRisoB, uRisoC;
    varying vec2 vUv;

    float lum(vec3 c) { return dot(c, vec3(0.2126, 0.7152, 0.0722)); }

    // Deterministic stateless hash keyed strictly on pixel coord + quantized frame time.
    float hash12(vec2 p) {
      vec3 p3 = fract(vec3(p.xyx) * 0.1031);
      p3 += dot(p3, p3.yzx + 33.33);
      return fract((p3.x + p3.y) * p3.z);
    }

    float linDepth(vec2 uv) {
      float d = texture2D(tDepth, clamp(uv, vec2(0.0), vec2(1.0))).r;
      return (2.0 * uNear * uFar) / max(0.0001, (uFar + uNear - (d * 2.0 - 1.0) * (uFar - uNear)));
    }

    vec3 sampleDof(vec2 uv, float cocPx) {
      if (cocPx < 0.35) return texture2D(tDiffuse, uv).rgb;
      vec2 px = cocPx / max(uRes, vec2(1.0));
      vec3 acc = texture2D(tDiffuse, uv).rgb * 0.20;
      float wsum = 0.20;
      // 12-tap Vogel-like fixed bokeh disk (deterministic, brisk on SwiftShader)
      const vec2 TAPS[12] = vec2[12](
        vec2( 1.00,  0.00), vec2( 0.50,  0.87), vec2(-0.50,  0.87),
        vec2(-1.00,  0.00), vec2(-0.50, -0.87), vec2( 0.50, -0.87),
        vec2( 0.45,  0.22), vec2(-0.22,  0.45), vec2(-0.45, -0.22),
        vec2( 0.22, -0.45), vec2( 0.78, -0.52), vec2(-0.78,  0.52)
      );
      float zCenter = linDepth(uv);
      for (int i = 0; i < 12; i++) {
        vec2 suv = clamp(uv + TAPS[i] * px, vec2(0.0), vec2(1.0));
        float zTap = linDepth(suv);
        float w = (zTap >= zCenter - 0.35) ? 1.0 : 0.35;
        acc += texture2D(tDiffuse, suv).rgb * w;
        wsum += w;
      }
      return acc / wsum;
    }

    float sobelEdge(vec2 uv, float widthPx) {
      vec2 px = (widthPx * 0.5) / max(uRes, vec2(1.0));
      float zTL = linDepth(uv + vec2(-px.x,  px.y));
      float zTC = linDepth(uv + vec2(  0.0,  px.y));
      float zTR = linDepth(uv + vec2( px.x,  px.y));
      float zML = linDepth(uv + vec2(-px.x,   0.0));
      float zMC = linDepth(uv);
      float zMR = linDepth(uv + vec2( px.x,   0.0));
      float zBL = linDepth(uv + vec2(-px.x, -px.y));
      float zBC = linDepth(uv + vec2(  0.0, -px.y));
      float zBR = linDepth(uv + vec2( px.x, -px.y));
      float gxD = -zTL - 2.0 * zML - zBL + zTR + 2.0 * zMR + zBR;
      float gyD = -zTL - 2.0 * zTC - zTR + zBL + 2.0 * zBC + zBR;
      float dEdge = smoothstep(0.09, 0.34, length(vec2(gxD, gyD)) / max(zMC, 0.35));

      float lL = log2(1.0 + max(0.0, lum(texture2D(tRaw, uv - vec2(px.x, 0.0)).rgb)));
      float lR = log2(1.0 + max(0.0, lum(texture2D(tRaw, uv + vec2(px.x, 0.0)).rgb)));
      float lD = log2(1.0 + max(0.0, lum(texture2D(tRaw, uv - vec2(0.0, px.y)).rgb)));
      float lU = log2(1.0 + max(0.0, lum(texture2D(tRaw, uv + vec2(0.0, px.y)).rgb)));
      float lEdge = smoothstep(0.18, 0.52, length(vec2(lR - lL, lU - lD)));
      return clamp(max(dEdge, lEdge * 0.85), 0.0, 1.0);
    }

    vec3 srgbToLin(vec3 c) { return pow(max(c, vec3(0.0)), vec3(2.2)); }

    void main() {
      vec2 q = vUv - 0.5;
      float r2 = dot(q, q);
      float frameBucket = floor(uTime * 24.0 + 0.001);
      vec3 base;

      if (uMode > 0.5 && uMode < 1.5 && uDofAmount > 0.001) {
        float z = linDepth(vUv);
        float coc = clamp(abs(z - uFocusDist) / max(0.25, uFocusRange), 0.0, 1.0);
        base = sampleDof(vUv, coc * 7.0 * uDofAmount);
      } else {
        base = texture2D(tDiffuse, vUv).rgb;
      }

      // Subtle lateral chromatic aberration toward corners
      if (uCA > 0.00005) {
        vec2 shift = q * uCA * (0.4 + r2 * 2.2);
        base.r = mix(base.r, texture2D(tDiffuse, clamp(vUv + shift, vec2(0.0), vec2(1.0))).r, 0.85);
        base.b = mix(base.b, texture2D(tDiffuse, clamp(vUv - shift, vec2(0.0), vec2(1.0))).b, 0.85);
      }

      // Warm film halation extracted from diff between bloomed buffer and raw HDR buffer
      if (uHalation > 0.001) {
        vec3 raw = texture2D(tRaw, vUv).rgb;
        vec3 bloomOnly = max(base - raw, vec3(0.0));
        vec3 haloTint = vec3(1.0, 0.28, 0.09);
        base += bloomOnly * haloTint * uHalation;
      }

      // Lift / Gamma / Gain + saturation in linear space
      vec3 col = max(base, vec3(0.0));
      float L = lum(col);
      col = mix(vec3(L), col, uSat);
      col = max(col * uGain + uLift, vec3(0.0));
      col = pow(col, 1.0 / max(uGamma, vec3(0.2)));

      vec3 paperL = srgbToLin(uPaperCol);
      vec3 inkL = srgbToLin(uInkCol);

      if (uMode > 1.5 && uMode < 2.5) {
        // ink-plate: crisp Sobel depth+luma outlines (>=2.5px) + muted litho wash + tooth
        float edge = sobelEdge(vUv, uEdgeWidth);
        float tone = clamp(L / (L + 0.55), 0.0, 1.0);
        float stepped = mix(tone, floor(tone * 5.0 + 0.35) / 5.0, 0.55);
        float tooth = 0.94 + (hash12(floor(gl_FragCoord.xy * 0.65) + 19.0) - 0.5) * 0.12;
        vec3 tint = mix(vec3(1.0), col / max(L, 0.08), 0.48);
        vec3 fill = paperL * tint * (0.34 + 0.66 * stepped) * tooth;
        vec2 fc = gl_FragCoord.xy;
        float hatch = smoothstep(0.35, 0.7, sin((fc.x + fc.y) * 0.78) * 0.5 + 0.5);
        fill *= mix(1.0, 0.68 + 0.32 * hatch, smoothstep(0.38, 0.12, tone) * 0.65);
        col = mix(fill, inkL, edge * 0.94);
      } else if (uMode > 2.5 && uMode < 3.5) {
        // print-riso: 3-plate misregistered subtractive risograph + halftone
        vec2 px = uRisoOffset / max(uRes, vec2(1.0));
        vec3 cA = texture2D(tRaw, clamp(vUv + vec2( px.x, -px.y * 0.6), vec2(0.0), vec2(1.0))).rgb;
        vec3 cB = texture2D(tRaw, clamp(vUv + vec2(-px.x * 0.85, px.y), vec2(0.0), vec2(1.0))).rgb;
        float edge = sobelEdge(vUv, uEdgeWidth);
        float lA = clamp(1.0 - (cA.r * 0.7 + cA.g * 0.3) / ((cA.r * 0.7 + cA.g * 0.3) + 0.42), 0.0, 1.0);
        float lB = clamp(1.0 - (cB.b * 0.7 + cB.g * 0.3) / ((cB.b * 0.7 + cB.g * 0.3) + 0.42), 0.0, 1.0);
        float ang = 0.52;
        vec2 rot = mat2(cos(ang), -sin(ang), sin(ang), cos(ang)) * (gl_FragCoord.xy * 0.72);
        float dotP = sin(rot.x) * sin(rot.y) * 0.5 + 0.5;
        float covA = smoothstep(dotP * 0.45, dotP * 0.45 + 0.45, lA * 0.88);
        float covB = smoothstep((1.0 - dotP) * 0.45, (1.0 - dotP) * 0.45 + 0.45, lB * 0.82);
        vec3 outL = paperL;
        outL = mix(outL, outL * mix(vec3(1.0), srgbToLin(uRisoA), 0.88), covA);
        outL = mix(outL, outL * mix(vec3(1.0), srgbToLin(uRisoB), 0.88), covB);
        outL = mix(outL, srgbToLin(uRisoC), edge * 0.86);
        col = outL;
      } else if (uMode > 3.5) {
        // stark-flash: photocopy threshold + sharp contour + optional flash invert
        float edge = sobelEdge(vUv, uEdgeWidth);
        float n = (hash12(gl_FragCoord.xy + frameBucket * 17.7) - 0.5) * 0.14;
        float mask = smoothstep(uThreshold - 0.05, uThreshold + 0.05, L + n);
        vec3 outL = mix(inkL, paperL, mask);
        outL = mix(outL, inkL, edge * 0.75);
        col = mix(outL, mix(paperL, inkL, clamp(lum(outL) * 1.4, 0.0, 1.0)), uInvert);
      }

      // Vignette
      float vig = 1.0 - uVignette * smoothstep(0.16, 0.84, r2 * 1.5);
      col *= max(0.0, vig);

      // Subtle deterministic film grain applied in soft display-like scale before AgX
      float g = (hash12(gl_FragCoord.xy + vec2(frameBucket * 41.3, frameBucket * 13.7)) - 0.5) * uGrain;
      col = max(col + g * (0.28 + col * 0.65), vec3(0.0));

      gl_FragColor = vec4(col, 1.0);
    }
  `,
};

export function createPostStack(renderer, width, height, opts = {}) {
  const W = Math.max(1, width | 0);
  const H = Math.max(1, height | 0);

  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = opts.exposure ?? 1.08;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  const makeSceneRT = (w, h) => {
    const dt = new THREE.DepthTexture(Math.max(1, w), Math.max(1, h));
    dt.type = THREE.UnsignedIntType;
    return new THREE.WebGLRenderTarget(Math.max(1, w), Math.max(1, h), {
      type: THREE.HalfFloatType,
      format: THREE.RGBAFormat,
      minFilter: THREE.LinearFilter,
      magFilter: THREE.LinearFilter,
      depthBuffer: true,
      depthTexture: dt,
    });
  };

  let sceneRT = makeSceneRT(W, H);
  const compRT = new THREE.WebGLRenderTarget(W, H, {
    type: THREE.HalfFloatType,
    format: THREE.RGBAFormat,
    minFilter: THREE.LinearFilter,
    magFilter: THREE.LinearFilter,
    depthBuffer: false,
  });

  const composer = new EffectComposer(renderer, compRT);
  composer.setPixelRatio(1);
  composer.setSize(W, H);

  const blitPass = new ShaderPass(BLIT_SHADER);
  blitPass.uniforms.tSrc.value = sceneRT.texture;
  composer.addPass(blitPass);

  const bloomPass = new UnrealBloomPass(new THREE.Vector2(W, H), 0.24, 0.42, 0.88);
  composer.addPass(bloomPass);

  const lookPass = new ShaderPass(LOOK_SHADER);
  lookPass.uniforms.tRaw.value = sceneRT.texture;
  lookPass.uniforms.tDepth.value = sceneRT.depthTexture;
  lookPass.uniforms.uRes.value.set(W, H);
  composer.addPass(lookPass);

  const outputPass = new OutputPass();
  composer.addPass(outputPass);

  let activePreset = "filmic-optical";

  function applyPreset(nameOrObj = "filmic-optical", overrides = null) {
    let baseName = typeof nameOrObj === "string" ? nameOrObj : (nameOrObj?.name || "filmic-optical");
    if (!(baseName in POST_PRESETS)) baseName = "filmic-optical";
    activePreset = baseName;
    const cfg = Object.assign(
      {},
      POST_PRESETS[baseName],
      typeof nameOrObj === "object" && nameOrObj ? nameOrObj : null,
      overrides || null
    );
    const modeVal = typeof cfg.mode === "string" ? (MODE_INDEX[cfg.mode] ?? 0) : (cfg.mode ?? 0);
    renderer.toneMappingExposure = cfg.exposure ?? 1.08;
    bloomPass.strength = cfg.bloomStrength ?? 0.24;
    bloomPass.radius = cfg.bloomRadius ?? 0.42;
    bloomPass.threshold = cfg.bloomThreshold ?? 0.88;
    const u = lookPass.uniforms;
    u.uMode.value = modeVal;
    u.uHalation.value = cfg.halation ?? 0.22;
    u.uCA.value = cfg.ca ?? 0.0008;
    u.uDofAmount.value = cfg.dofAmount ?? 0.0;
    u.uFocusDist.value = cfg.focusDist ?? 6.5;
    u.uFocusRange.value = cfg.focusRange ?? 4.5;
    u.uVignette.value = cfg.vignette ?? 0.34;
    u.uGrain.value = cfg.grain ?? 0.022;
    u.uSat.value = cfg.sat ?? 1.04;
    u.uLift.value.set(cfg.lift[0], cfg.lift[1], cfg.lift[2]);
    u.uGamma.value.set(cfg.gamma[0], cfg.gamma[1], cfg.gamma[2]);
    u.uGain.value.set(cfg.gain[0], cfg.gain[1], cfg.gain[2]);
    u.uEdgeWidth.value = cfg.edgeWidth ?? 2.6;
    u.uPaperCol.value.set(cfg.paperCol[0], cfg.paperCol[1], cfg.paperCol[2]);
    u.uInkCol.value.set(cfg.inkCol[0], cfg.inkCol[1], cfg.inkCol[2]);
    u.uRisoOffset.value = cfg.risoOffset ?? 3.0;
    u.uRisoA.value.set(cfg.risoA[0], cfg.risoA[1], cfg.risoA[2]);
    u.uRisoB.value.set(cfg.risoB[0], cfg.risoB[1], cfg.risoB[2]);
    u.uRisoC.value.set(cfg.risoC[0], cfg.risoC[1], cfg.risoC[2]);
    u.uThreshold.value = cfg.threshold ?? 0.30;
    u.uInvert.value = cfg.invert ?? 0.0;
  }

  applyPreset(opts.preset || "filmic-optical", opts.overrides || null);

  return {
    presets: Object.keys(POST_PRESETS),
    composer,
    bloomPass,
    lookPass,
    outputPass,
    uniforms: lookPass.uniforms,
    getPreset: () => activePreset,
    applyPreset,
    resize(w, h) {
      const nw = Math.max(1, w | 0);
      const nh = Math.max(1, h | 0);
      sceneRT.depthTexture?.dispose();
      sceneRT.dispose();
      sceneRT = makeSceneRT(nw, nh);
      blitPass.uniforms.tSrc.value = sceneRT.texture;
      lookPass.uniforms.tRaw.value = sceneRT.texture;
      lookPass.uniforms.tDepth.value = sceneRT.depthTexture;
      lookPass.uniforms.uRes.value.set(nw, nh);
      composer.setSize(nw, nh);
      bloomPass.resolution.set(nw, nh);
    },
    render(scene, camera, t = 0, preset = null, overrides = null) {
      if (preset !== null || overrides !== null) {
        applyPreset(preset ?? activePreset, overrides);
      }
      lookPass.uniforms.uTime.value = t;
      lookPass.uniforms.uNear.value = camera.near;
      lookPass.uniforms.uFar.value = camera.far;
      const prevTM = renderer.toneMapping;
      renderer.toneMapping = THREE.NoToneMapping;
      renderer.setRenderTarget(sceneRT);
      renderer.clear(true, true, true);
      renderer.render(scene, camera);
      renderer.setRenderTarget(null);
      renderer.toneMapping = prevTM;
      composer.render(0);
    },
    dispose() {
      sceneRT.depthTexture?.dispose();
      sceneRT.dispose();
      compRT.dispose();
      composer.dispose();
    },
  };
}
