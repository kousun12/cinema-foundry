// Procedural HDR-intensity PMREM studio environments for Three.js r187.
// Eliminates flat "WebGL plastic" reflections with zero external network fetches.
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

function addCard(scene, pos, look, size, colorHex, intensity) {
  const mat = new THREE.MeshBasicMaterial({
    color: new THREE.Color(colorHex).multiplyScalar(intensity),
    side: THREE.DoubleSide,
  });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(size[0], size[1]), mat);
  mesh.position.set(pos[0], pos[1], pos[2]);
  mesh.lookAt(look[0], look[1], look[2]);
  scene.add(mesh);
}

function addDome(scene, topHex, horizonHex, bottomHex, intensity = 1.0) {
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    uniforms: {
      uTop: { value: new THREE.Color(topHex).multiplyScalar(intensity) },
      uHor: { value: new THREE.Color(horizonHex).multiplyScalar(intensity) },
      uBot: { value: new THREE.Color(bottomHex).multiplyScalar(intensity) },
    },
    vertexShader: `varying vec3 vDir; void main(){ vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }`,
    fragmentShader: `
      uniform vec3 uTop, uHor, uBot;
      varying vec3 vDir;
      void main(){
        float y = vDir.y;
        vec3 col = y >= 0.0 ? mix(uHor, uTop, pow(y, 0.65)) : mix(uHor, uBot, pow(-y, 0.7));
        gl_FragColor = vec4(col, 1.0);
      }`,
  });
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(24, 32, 16), mat));
}

export const STUDIO_PRESETS = [
  "softbox-warm",
  "gallery-void",
  "overcast-dome",
  "sodium-night",
  "brutalist-skylight",
  "room-neutral",
];

export function createStudioEnv(renderer, preset = "softbox-warm", opts = {}) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  pmrem.compileEquirectangularShader();
  const intensity = opts.intensity ?? 1.0;

  let rt;
  if (preset === "room-neutral") {
    const room = new RoomEnvironment();
    rt = pmrem.fromScene(room, 0.04);
    room.dispose();
  } else {
    const envScene = new THREE.Scene();
    if (preset === "gallery-void") {
      addDome(envScene, "#161922", "#0b0d12", "#040507", 0.9 * intensity);
      addCard(envScene, [6, 9, 4], [0, 0, 0], [5, 10], "#fff4e4", 7.5 * intensity);
      addCard(envScene, [-8, 3.5, -5], [0, 0, 0], [4, 7], "#8fb6e8", 3.6 * intensity);
      addCard(envScene, [0, 12, -2], [0, 0, 0], [10, 2.2], "#e8edf5", 4.5 * intensity);
    } else if (preset === "overcast-dome") {
      addDome(envScene, "#cfd8e3", "#b8bec4", "#3d3f42", 1.15 * intensity);
      addCard(envScene, [4, 11, 5], [0, 0, 0], [14, 14], "#f4f6f8", 2.8 * intensity);
      addCard(envScene, [-9, 4, 2], [0, 0, 0], [10, 6], "#dce6f2", 1.7 * intensity);
      addCard(envScene, [0, -7, 0], [0, 0, 0], [18, 18], "#4c463f", 0.45 * intensity);
    } else if (preset === "sodium-night") {
      addDome(envScene, "#090f1d", "#1b1c26", "#090707", 0.85 * intensity);
      addCard(envScene, [7, 6.5, 4], [0, 0, 0], [4.5, 2.2], "#ff9d3b", 9.0 * intensity);
      addCard(envScene, [-8, 5, -6], [0, 0, 0], [6, 9], "#3f78b8", 4.2 * intensity);
      addCard(envScene, [1, 2.2, -9], [0, 0, 0], [10, 1.2], "#ff6e2e", 5.0 * intensity);
      addCard(envScene, [-3, -5, 4], [0, 0, 0], [12, 8], "#3a2515", 0.9 * intensity);
    } else if (preset === "brutalist-skylight") {
      addDome(envScene, "#202429", "#15171a", "#0c0c0d", 0.85 * intensity);
      // Narrow razor-sharp overhead oculus/slit
      addCard(envScene, [0.5, 11.5, 0.2], [0, 0, 0], [1.9, 13], "#eef3fa", 12.0 * intensity);
      addCard(envScene, [9, 2.5, 3], [0, 0, 0], [5, 4], "#d4c3ab", 1.9 * intensity);
      addCard(envScene, [-9, 2.0, -2], [0, 0, 0], [5, 4], "#7e8ea3", 1.6 * intensity);
      addCard(envScene, [0, -7, 0], [0, 0, 0], [16, 16], "#5c5750", 0.7 * intensity);
    } else {
      // softbox-warm (default editorial lighting studio)
      addDome(envScene, "#242833", "#181a21", "#0c0b0d", 0.95 * intensity);
      addCard(envScene, [6.5, 6.0, 5.0], [0, 0, 0], [7, 5], "#ffeed9", 6.2 * intensity);
      addCard(envScene, [-7.5, 4.0, 2.0], [0, 0, 0], [8, 6], "#b7d0f2", 2.8 * intensity);
      addCard(envScene, [-1.5, 8.0, -7.5], [0, 0, 0], [9, 2.6], "#fff7eb", 5.8 * intensity);
      addCard(envScene, [0, -6.5, 0], [0, 0, 0], [18, 18], "#423a32", 0.55 * intensity);
    }
    rt = pmrem.fromScene(envScene, 0.035);
    envScene.traverse((obj) => {
      if (obj.isMesh) {
        obj.geometry?.dispose();
        obj.material?.dispose();
      }
    });
  }
  pmrem.dispose();
  return {
    preset,
    renderTarget: rt,
    texture: rt.texture,
    apply(scene, envIntensity = 1.0, asBackground = false) {
      scene.environment = rt.texture;
      if ("environmentIntensity" in scene) scene.environmentIntensity = envIntensity;
      if (asBackground) scene.background = rt.texture;
    },
    dispose() {
      rt.dispose();
    },
  };
}
