// Cinema Foundry v4 Look Kit Facade (04_look.js)
// Permanent fix #1 from runtime v3: resolves G.CF.tex lazily on demand (never at module load before 20_textures.js).
// Permanent fix #2 from runtime v3: delegates post-processing to G.CF_THREE.createPostStack which terminates
// through THREE.AgXToneMapping + OutputPass for exact linear -> sRGB encoding across all 5 presets.
(function (G) {
  "use strict";

  function getThreeKit() {
    return G.CF_THREE || null;
  }

  function createStudioEnv(renderer, preset = "softbox-warm", opts = {}) {
    const kit = getThreeKit();
    if (!kit || !kit.createStudioEnv) return null;
    return kit.createStudioEnv(renderer, preset, opts);
  }

  function createMaterial(preset = "plaster", opts = {}) {
    const kit = getThreeKit();
    if (kit && kit.createPBRMaterial) {
      return kit.createPBRMaterial(preset, opts);
    }
    if (!G.THREE) return null;
    return new G.THREE.MeshStandardMaterial({ color: opts.color || "#d8cbb8", roughness: opts.roughness ?? 0.8, metalness: opts.metalness ?? 0.05 });
  }

  function enableShadows(renderer, keyLight, opts = {}) {
    if (!renderer || !keyLight || !G.THREE) return;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = G.THREE.PCFSoftShadowMap;
    keyLight.castShadow = true;
    const sz = opts.mapSize || 2048;
    keyLight.shadow.mapSize.set(sz, sz);
    const d = opts.extent || 14;
    keyLight.shadow.camera.left = -d;
    keyLight.shadow.camera.right = d;
    keyLight.shadow.camera.top = d;
    keyLight.shadow.camera.bottom = -d;
    keyLight.shadow.camera.near = opts.near || 0.5;
    keyLight.shadow.camera.far = opts.far || 80;
    keyLight.shadow.bias = opts.bias ?? -0.0004;
    keyLight.shadow.normalBias = opts.normalBias ?? 0.025;
  }

  function createPost(renderer, width, height, opts = {}) {
    const kit = getThreeKit();
    if (!kit || !kit.createPostStack) return null;
    return kit.createPostStack(renderer, width, height, opts);
  }

  function createSpitePipeline(renderer, opts = {}) {
    const kit = getThreeKit();
    if (!kit || !kit.createSpitePipeline) return null;
    return kit.createSpitePipeline(renderer, opts);
  }

  G.CF = G.CF || {};
  G.CF.look = {
    get PRESETS() { return getThreeKit()?.MATERIAL_PRESETS || {}; },
    get POST_PRESETS() { return getThreeKit()?.POST_PRESETS || {}; },
    get STUDIO_PRESETS() { return getThreeKit()?.STUDIO_PRESETS || []; },
    createStudioEnv,
    createMaterial,
    enableShadows,
    createPost,
    createSpitePipeline,
  };
})(window);
