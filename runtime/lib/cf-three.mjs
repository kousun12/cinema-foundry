// Tree-shaken Three.js r187 ESM core bundle entrypoint for Cinema Foundry v2.
// Loaded ONLY when film.json has include_three: true (default).
// Pure 2D / GLSL / SVG films set include_three: false to ship 0 bytes of Three.js.
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import * as BufferGeometryUtils from "three/addons/utils/BufferGeometryUtils.js";
import { RectAreaLightUniformsLib } from "three/addons/lights/RectAreaLightUniformsLib.js";
import { RectAreaLightHelper } from "three/addons/helpers/RectAreaLightHelper.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "meshoptimizer/meshopt_decoder.module.js";
import { RGBELoader } from "three/addons/loaders/RGBELoader.js";
import { createStudioEnv, STUDIO_PRESETS } from "./cf-studios.mjs";
import { createPBRMaterial, MATERIAL_PRESETS } from "./cf-materials.mjs";
import { createPostStack, POST_PRESETS } from "./cf-post-presets.mjs";

const _gltfLoader = new GLTFLoader();
_gltfLoader.setMeshoptDecoder(MeshoptDecoder);
const _rgbeLoader = new RGBELoader();

function loadGLBDataUri(dataUri) {
  return new Promise((resolve, reject) => {
    _gltfLoader.load(dataUri, resolve, undefined, reject);
  });
}

function loadHDRDataUri(renderer, dataUri, envIntensity = 1.0) {
  return new Promise((resolve, reject) => {
    _rgbeLoader.load(
      dataUri,
      (hdrTex) => {
        const pmrem = new THREE.PMREMGenerator(renderer);
        pmrem.compileEquirectangularShader();
        const rt = pmrem.fromEquirectangular(hdrTex);
        hdrTex.dispose();
        pmrem.dispose();
        resolve({
          renderTarget: rt,
          texture: rt.texture,
          apply(scene, intensity = envIntensity, asBackground = false) {
            scene.environment = rt.texture;
            if ("environmentIntensity" in scene) scene.environmentIntensity = intensity;
            if (asBackground) scene.background = rt.texture;
          },
          dispose() { rt.dispose(); },
        });
      },
      undefined,
      reject
    );
  });
}

// Exposes global THREE + CF_THREE for numbered src/NN_*.js modules.
// Note: films authored directly as ESM can import from "cf-three" as well.
if (typeof window !== "undefined") {
  window.THREE = THREE;
  window.CF_THREE = {
    THREE,
    version: "0.187.0",
    RoundedBoxGeometry,
    BufferGeometryUtils,
    RectAreaLightUniformsLib,
    RectAreaLightHelper,
    GLTFLoader,
    MeshoptDecoder,
    RGBELoader,
    loadGLBDataUri,
    loadHDRDataUri,
    createStudioEnv,
    STUDIO_PRESETS,
    createPBRMaterial,
    MATERIAL_PRESETS,
    createPostStack,
    POST_PRESETS,
  };
}

export {
  THREE,
  RoundedBoxGeometry,
  BufferGeometryUtils,
  RectAreaLightUniformsLib,
  RectAreaLightHelper,
  GLTFLoader,
  MeshoptDecoder,
  RGBELoader,
  loadGLBDataUri,
  loadHDRDataUri,
  createStudioEnv,
  STUDIO_PRESETS,
  createPBRMaterial,
  MATERIAL_PRESETS,
  createPostStack,
  POST_PRESETS,
};
