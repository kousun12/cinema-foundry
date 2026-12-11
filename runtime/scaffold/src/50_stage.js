// Cinema Foundry v4 Channel/Reel Stage Registry (50_stage.js)
// Films register pure deterministic channels keyed by edit.json "source" name via CF.stage.register(name, reel).
// Each reel implements: { async init(env), resize(w, h), render(localT, ctx), stats?() }.
// Default starter scene renders a calibrated 3-point PBR gallery study exercising AgX + all 5 post presets.
(function (G) {
  "use strict";
  const U = G.CF.util;
  const Look = G.CF.look;
  const Tex = G.CF.tex;

  const channels = new Map();
  let env = null;
  let defaultState = null;

  function register(name, reel) {
    channels.set(String(name), reel);
  }

  function initDefault(e) {
    const THREE = G.THREE;
    if (!THREE) return;
    const renderer = new THREE.WebGLRenderer({ canvas: e.glCanvas, antialias: true, powerPreference: "high-performance", preserveDrawingBuffer: true });
    renderer.setPixelRatio(1);
    renderer.setSize(e.width, e.height, false);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#11141c");
    scene.fog = new THREE.FogExp2("#11141c", 0.045);

    const studio = Look.createStudioEnv(renderer, "brutalist-skylight", { intensity: 1.0 });
    if (studio) studio.apply(scene, 0.95);

    const camera = new THREE.PerspectiveCamera(40, e.width / Math.max(1, e.height), 0.1, 80);
    const key = new THREE.DirectionalLight("#ffebd2", 3.2);
    key.position.set(5, 8, 4);
    Look.enableShadows(renderer, key, { mapSize: 1024, extent: 10 });
    scene.add(key);

    const rim = new THREE.DirectionalLight("#8cb4eb", 1.15);
    rim.position.set(-6, 4, -5);
    scene.add(rim);

    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(28, 28),
      Look.createMaterial("travertine", { color: "#9c9182", roughness: 0.72, repeat: 6, seed: 3 })
    );
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    scene.add(floor);

    const plinthGeo = G.CF_THREE?.RoundedBoxGeometry ? new G.CF_THREE.RoundedBoxGeometry(2.6, 0.45, 2.6, 4, 0.05) : new THREE.BoxGeometry(2.6, 0.45, 2.6);
    const plinth = new THREE.Mesh(plinthGeo, Look.createMaterial("concrete", { color: "#4e5259", repeat: 2, seed: 9 }));
    plinth.position.set(0, 0.225, 0);
    plinth.castShadow = true;
    plinth.receiveShadow = true;
    scene.add(plinth);

    const hero = new THREE.Mesh(
      new THREE.TorusKnotGeometry(0.82, 0.26, 128, 24),
      Look.createMaterial("brass", { color: "#d4a45a", roughness: 0.26, metalness: 0.92, seed: 12 })
    );
    hero.position.set(0, 1.55, 0);
    hero.castShadow = true;
    hero.receiveShadow = true;
    scene.add(hero);

    const beacon = new THREE.Mesh(
      new THREE.SphereGeometry(0.18, 24, 16),
      Look.createMaterial("porcelain", { emissive: "#ffb366", emissiveIntensity: 3.4, color: "#fff3e0" })
    );
    beacon.castShadow = false;
    scene.add(beacon);

    const pillarMat = Look.createMaterial("plaster", { color: "#c2b6a3", repeat: 3, seed: 21 });
    for (let i = -2; i <= 2; i++) {
      if (i === 0) continue;
      const p = new THREE.Mesh(new THREE.BoxGeometry(0.7, 7, 0.7), pillarMat);
      p.position.set(i * 3.1, 3.5, -4.8);
      p.castShadow = true;
      p.receiveShadow = true;
      scene.add(p);
    }

    const post = Look.createPost(renderer, e.width, e.height, { preset: "filmic-optical" });
    defaultState = { renderer, scene, camera, hero, beacon, post, studio };
  }

  function renderDefault(localT, ctx) {
    const s = defaultState;
    if (!s) return;
    const spin = Number(ctx.params?.spin ?? 1.0);
    const ang = localT * 0.48 * spin;
    s.hero.rotation.set(ang * 0.7, ang * 1.15, Math.sin(ang * 0.5) * 0.25);
    s.beacon.position.set(Math.cos(ang * 1.4) * 1.75, 1.65 + Math.sin(ang * 2.1) * 0.35, Math.sin(ang * 1.4) * 1.35);
    const camName = ctx.camera || "wide";
    if (camName === "close") {
      s.camera.position.set(Math.sin(ang * 0.25) * 1.4, 1.75, 2.85);
      s.camera.lookAt(0, 1.55, 0);
    } else if (camName === "low") {
      s.camera.position.set(-2.9, 0.72, 3.6);
      s.camera.lookAt(0, 1.7, -0.4);
    } else {
      s.camera.position.set(Math.sin(ang * 0.22) * 3.2, 2.35, 5.8 - Math.cos(ang * 0.22) * 0.6);
      s.camera.lookAt(0, 1.35, -0.5);
    }
    s.post.render(s.scene, s.camera, ctx.t, ctx.postPreset, ctx.postOverrides);
    const c2 = env.canvas2d.getContext("2d");
    c2.clearRect(0, 0, env.width, env.height);
    if (ctx.overlay && ctx.overlay.text) {
      c2.save();
      if (ctx.overlay.bg) {
        c2.fillStyle = ctx.overlay.bg;
        c2.fillRect(0, 0, env.width, env.height);
      }
      c2.fillStyle = ctx.overlay.color || "#f4efe6";
      c2.font = ctx.overlay.font || `400 ${Math.round(env.height * 0.11)}px "Instrument Serif", Georgia, serif`;
      c2.textAlign = "center";
      c2.textBaseline = "middle";
      c2.fillText(ctx.overlay.text, env.width * 0.5, env.height * 0.5);
      c2.restore();
    }
    Tex.drawFilmFinish2D(c2, env.width, env.height, ctx.t, { fade: ctx.fade, letterbox: Number(ctx.params?.letterbox ?? 0) });
  }

  async function init(domEnv) {
    env = Object.assign({}, domEnv);
    env.images = await Tex.preloadAllImages();
    env.canvas2d.width = env.width;
    env.canvas2d.height = env.height;
    if (channels.size === 0) {
      initDefault(env);
    } else {
      for (const reel of channels.values()) {
        if (typeof reel.init === "function") await reel.init(env);
      }
    }
  }

  function resize(w, h) {
    if (!env) return;
    env.width = w;
    env.height = h;
    env.canvas2d.width = w;
    env.canvas2d.height = h;
    if (defaultState) {
      defaultState.renderer.setSize(w, h, false);
      defaultState.camera.aspect = w / Math.max(1, h);
      defaultState.camera.updateProjectionMatrix();
      defaultState.post.resize(w, h);
    }
    for (const reel of channels.values()) {
      if (typeof reel.resize === "function") reel.resize(w, h);
    }
  }

  function render(t, ctx) {
    const source = ctx.cut?.source || "main";
    const reel = channels.get(source) || (channels.size > 0 ? channels.values().next().value : null);
    if (reel && typeof reel.render === "function") {
      return reel.render(ctx.localT, ctx);
    }
    return renderDefault(ctx.localT, ctx);
  }

  function stats() {
    if (defaultState) {
      const info = defaultState.renderer.info.render;
      return { calls: info.calls, triangles: info.triangles, preset: defaultState.post.getPreset() };
    }
    for (const reel of channels.values()) {
      if (typeof reel.stats === "function") return reel.stats();
    }
    return null;
  }

  G.CF = G.CF || {};
  G.CF.stage = { register, init, resize, render, stats, channels, getEnv: () => env };
})(window);
