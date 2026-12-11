// Optional Cinema Foundry v2 adapter wrapping Jaume Sanchez's MIT-licensed
// spite/codevember-2026 Three.js r187 forward PBR/GI pipeline (PCSS shadows,
// GTAO + SSIL single-bounce GI, MSAA, bloom, DoF, studio HDR, AgX).
// Copyright (c) 2026 Jaume Sanchez (MIT) — see THIRD_PARTY_NOTICES.md.
// Enabled per film with "three_pipeline": "spite" in film.json (default stays "post-stack"
// for predictable sub-second SwiftShader captures and instant 5-preset cut switching).
import "./cf-three.mjs";
import { Pipeline, TIERS } from "spite-modules/pipeline/Pipeline.js";
import { PipelineMaterial } from "spite-modules/pipeline/PipelineMaterial.js";
import { createStudioEnvironment, applyEnvironment } from "spite-modules/pipeline/studio.js";
import { globalUniforms } from "spite-modules/pipeline/uniforms.js";

export function createSpitePipeline(renderer, opts = {}) {
  const tier = opts.quality || "low";
  const pipeline = new Pipeline(renderer, {
    quality: tier,
    useUrl: false,
    taa: false,
    motionBlur: false,
    gi: opts.gi ?? true,
    shadows: opts.shadows ?? true,
    bloom: opts.bloom ?? true,
    dof: opts.dof ?? false,
    ...opts,
  });
  return {
    pipeline,
    tiers: TIERS,
    globalUniforms,
    setSize(w, h) { pipeline.setSize(Math.max(1, w | 0), Math.max(1, h | 0)); },
    render(scene, camera) {
      // Reset temporal accumulation & frame counter so random-access seek(t) stays deterministic.
      if (globalUniforms?.frame) globalUniforms.frame.value = 0;
      if (typeof pipeline.restartAccumulation === "function") pipeline.restartAccumulation();
      if (typeof pipeline.markMoving === "function") pipeline.markMoving();
      pipeline.render(scene, camera);
    },
    dispose() { if (typeof pipeline.dispose === "function") pipeline.dispose(); },
  };
}

if (typeof window !== "undefined" && window.CF_THREE) {
  Object.assign(window.CF_THREE, {
    spite: { Pipeline, PipelineMaterial, TIERS, createStudioEnvironment, applyEnvironment, globalUniforms },
    createSpitePipeline,
  });
}

export { Pipeline, PipelineMaterial, TIERS, createStudioEnvironment, applyEnvironment, globalUniforms };
