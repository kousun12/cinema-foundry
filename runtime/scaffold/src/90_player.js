// Cinema Foundry v4 Player Shell, Deterministic Clock & window.__FILM__ API (90_player.js)
// Preserves 100% compatibility with cinema-foundry@1 hooks while adding @2 EDL/audioGrid fields.
(function (G) {
  "use strict";
  const U = G.CF.util;
  const Edit = G.CF.edit;
  const Stage = G.CF.stage;
  const Audio = G.CF.audio;
  const Bus = G.CF.bus.createBus();
  G.CF.clockBus = Bus;

  const duration = Number(Edit.duration) || 60;
  const fps = Number(Edit.fps) || 24;
  let playing = false;
  let currentTime = 0;
  let lastPerf = 0;
  let rafId = 0;

  const dom = {
    wrap: document.getElementById("stage-wrap"),
    glCanvas: document.getElementById("stage-gl"),
    canvas2d: document.getElementById("stage-2d"),
    svgHost: document.getElementById("stage-svg"),
    caption: document.getElementById("caption-layer"),
    titleCard: document.getElementById("title-card"),
    btnStart: document.getElementById("btn-play-start"),
    hud: document.getElementById("hud"),
    hudPlay: document.getElementById("hud-play"),
    hudScrubber: document.getElementById("hud-scrubber"),
    hudProgress: document.getElementById("hud-progress"),
    hudMarkers: document.getElementById("hud-markers"),
    hudTime: document.getElementById("hud-time"),
    hudShot: document.getElementById("hud-shot"),
    hudMute: document.getElementById("hud-mute"),
    hudFs: document.getElementById("hud-fs"),
  };

  function renderFrame(t) {
    currentTime = U.clamp(t, 0, duration);
    const ev = Edit.evaluate(currentTime);
    const beat = Bus.sample(currentTime);
    Stage.render(currentTime, {
      t: currentTime,
      duration,
      fps,
      frame: Math.floor(currentTime * fps + 1e-4),
      shot: ev.cut,
      cut: ev.cut,
      prevCut: ev.prevCut,
      nextCut: ev.nextCut,
      shotIndex: ev.index,
      u: ev.u,
      localT: ev.localT,
      shotElapsed: ev.shotElapsed,
      fade: ev.fade,
      camera: ev.camera,
      postPreset: ev.postPreset,
      postOverrides: ev.postOverrides,
      params: ev.params,
      overlay: ev.overlay,
      bus: Bus,
      beat,
    });

    const capText = (ev.cut && ev.cut.caption) || "";
    if (capText) {
      dom.caption.textContent = capText;
      dom.caption.classList.add("show");
    } else {
      dom.caption.classList.remove("show");
    }

    const pct = (currentTime / Math.max(1e-5, duration)) * 100;
    dom.hudProgress.style.width = `${pct.toFixed(3)}%`;
    dom.hudTime.textContent = `${U.fmtTime(currentTime)} / ${U.fmtTime(duration)}`;
    dom.hudShot.textContent = ev.cut ? `${ev.cut.id} · ${ev.cut.name}` : "—";
    dom.hudPlay.textContent = playing ? "❚❚" : "▶";
    return Stage.stats ? Stage.stats() : null;
  }

  function tick(now) {
    if (!playing) return;
    if (!lastPerf) lastPerf = now;
    const dt = Math.min(0.1, (now - lastPerf) / 1000);
    lastPerf = now;
    currentTime += dt;
    if (currentTime >= duration) {
      currentTime = duration;
      renderFrame(currentTime);
      pause();
      return;
    }
    renderFrame(currentTime);
    rafId = requestAnimationFrame(tick);
  }

  function play() {
    if (currentTime >= duration - 0.05) currentTime = 0;
    dom.titleCard.classList.remove("visible");
    playing = true;
    lastPerf = 0;
    if (Audio && Audio.playFrom) Audio.playFrom(currentTime, duration);
    cancelAnimationFrame(rafId);
    rafId = requestAnimationFrame(tick);
    dom.hudPlay.textContent = "❚❚";
  }

  function pause() {
    playing = false;
    cancelAnimationFrame(rafId);
    if (Audio && Audio.pause) Audio.pause();
    dom.hudPlay.textContent = "▶";
  }

  function seek(t) {
    const wasPlaying = playing;
    currentTime = U.clamp(Number(t) || 0, 0, duration);
    dom.titleCard.classList.remove("visible");
    const st = renderFrame(currentTime);
    if (wasPlaying && Audio && Audio.playFrom) Audio.playFrom(currentTime, duration);
    return st;
  }

  function buildMarkers() {
    dom.hudMarkers.innerHTML = "";
    for (const s of Edit.cuts) {
      if (s.start <= 0) continue;
      const el = document.createElement("div");
      el.className = "hud-marker";
      el.style.left = `${(s.start / duration) * 100}%`;
      dom.hudMarkers.appendChild(el);
    }
  }

  function handleResize() {
    const rect = dom.wrap.getBoundingClientRect();
    Stage.resize(Math.max(1, Math.round(rect.width)), Math.max(1, Math.round(rect.height)));
    renderFrame(currentTime);
  }

  dom.btnStart.addEventListener("click", () => play());
  dom.hudPlay.addEventListener("click", () => (playing ? pause() : play()));
  dom.hudScrubber.addEventListener("click", (ev) => {
    const r = dom.hudScrubber.getBoundingClientRect();
    seek(U.clamp((ev.clientX - r.left) / r.width, 0, 1) * duration);
  });
  dom.hudMute.addEventListener("click", () => {
    const next = !Audio.isMuted();
    Audio.setMuted(next);
    dom.hudMute.textContent = next ? "🔇" : "🔊";
  });
  dom.hudFs.addEventListener("click", () => {
    if (!document.fullscreenElement) dom.wrap.requestFullscreen?.();
    else document.exitFullscreen?.();
  });

  window.addEventListener("keydown", (ev) => {
    if (ev.code === "Space") { ev.preventDefault(); playing ? pause() : play(); }
    else if (ev.code === "ArrowRight") { ev.preventDefault(); seek(currentTime + 2); }
    else if (ev.code === "ArrowLeft") { ev.preventDefault(); seek(currentTime - 2); }
    else if (ev.key === "m" || ev.key === "M") { const n = !Audio.isMuted(); Audio.setMuted(n); dom.hudMute.textContent = n ? "🔇" : "🔊"; }
    else if (ev.key === "h" || ev.key === "H") { document.body.classList.toggle("ui-hidden"); }
    else if (ev.key === "f" || ev.key === "F") { if (!document.fullscreenElement) dom.wrap.requestFullscreen?.(); else document.exitFullscreen?.(); }
  });
  window.addEventListener("resize", handleResize);

  const query = new URLSearchParams(window.location.search);
  if (query.has("clean") || query.get("ui") === "0" || query.has("capture")) {
    document.body.classList.add("ui-hidden");
    dom.titleCard.classList.remove("visible");
  }

  const hook = {
    version: "cinema-foundry@2",
    compat: "cinema-foundry@1",
    ready: false,
    title: Edit.title,
    duration,
    fps,
    shots: Edit.cuts.map(s => ({
      id: s.id,
      name: s.name,
      source: s.source,
      start: s.start,
      end: s.end,
      hold: !!s.hold,
      camera: s.camera,
      postPreset: s.postPreset,
      mode: s.mode || "hybrid",
    })),
    edit: Edit,
    audioGrid: G.__AUDIO_GRID__ || null,
    postPresets: Object.keys(G.CF_THREE?.POST_PRESETS || {}),
    cutBoundaries: () => Edit.cutBoundaries(),
    play,
    pause,
    seek: (t) => seek(t),
    renderNow: (t) => renderFrame(typeof t === "number" ? t : currentTime),
    currentTime: () => currentTime,
    currentShot: (t) => Edit.evaluate(typeof t === "number" ? t : currentTime).cut,
    setUI: (visible) => {
      document.body.classList.toggle("ui-hidden", !visible);
      if (!visible) dom.titleCard.classList.remove("visible");
    },
    renderAudioOffline: (sr) => Audio.renderOffline(duration, sr),
    stats: () => (Stage.stats ? Stage.stats() : null),
  };
  G.__FILM__ = hook;

  (async function boot() {
    if (document.fonts && document.fonts.ready) {
      await document.fonts.ready.catch(() => {});
    }
    const rect = dom.wrap.getBoundingClientRect();
    await Stage.init({
      ...dom,
      width: Math.max(1, Math.round(rect.width || window.innerWidth || 1280)),
      height: Math.max(1, Math.round(rect.height || window.innerHeight || 720)),
    });
    buildMarkers();
    const startT = query.has("t") ? Number(query.get("t")) || 0 : 0;
    renderFrame(startT);
    hook.ready = true;
    if (query.get("play") === "1") play();
  })();
})(window);
