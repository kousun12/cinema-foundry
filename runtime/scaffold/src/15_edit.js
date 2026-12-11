// Cinema Foundry v4 Declarative EDL Layer (15_edit.js)
// Decouples pure localT scene/channel modules from timing, cut order, post-processing preset,
// per-cut primitive params (control_knobs), intentional hold:true flags, overlays, and sliced audio cues.
// Stage 6b Editor modifies ONLY src/edit.json — zero geometry rebuild required.
(function (G) {
  "use strict";
  const U = G.CF.util;

  function normalizeCut(raw, index) {
    const start = Number(raw.start ?? raw.t0 ?? 0);
    const end = Number(raw.end ?? raw.t1 ?? start + 2);
    return {
      id: String(raw.id || `C${String(index + 1).padStart(2, "0")}`),
      name: String(raw.name || raw.source || `Cut ${index + 1}`),
      source: String(raw.source || "main"),
      start,
      end,
      duration: Math.max(0, end - start),
      localStart: raw.localStart !== undefined ? Number(raw.localStart) : 0,
      rate: raw.rate !== undefined ? Number(raw.rate) : 1.0,
      hold: Boolean(raw.hold),
      camera: raw.camera || "default",
      postPreset: raw.postPreset || "filmic-optical",
      postOverrides: raw.postOverrides && typeof raw.postOverrides === "object" ? raw.postOverrides : null,
      params: raw.params && typeof raw.params === "object" ? raw.params : {},
      transition: raw.transition || { type: "cut", duration: 0 },
      overlay: raw.overlay || null,
      caption: raw.caption || "",
      mode: raw.mode || "hybrid",
      audioCues: Array.isArray(raw.audioCues) ? raw.audioCues : [],
    };
  }

  function loadEdit() {
    const raw = G.__EDIT__ || (G.CF.score && { duration: G.CF.score.duration, cuts: G.CF.score.shots }) || { duration: 60, cuts: [] };
    const cuts = (raw.cuts || raw.shots || []).map(normalizeCut);
    const inferred = cuts.length ? Math.max(...cuts.map(c => c.end)) : 60;
    const duration = Number(raw.duration ?? G.__FILM_META__?.duration ?? inferred) || 60;
    const fps = Number(raw.fps ?? G.__FILM_META__?.fps ?? 24) || 24;
    const audioTracks = Array.isArray(raw.audioTracks) ? raw.audioTracks : [];
    const audioSlices = Array.isArray(raw.audioSlices) ? raw.audioSlices : [];
    return {
      version: raw.version || 2,
      revision: raw.revision || 1,
      title: raw.title || G.__FILM_META__?.title || "Untitled",
      subtitle: raw.subtitle || G.__FILM_META__?.subtitle || "",
      duration,
      fps,
      cuts,
      audioTracks,
      audioSlices,
      notes: raw.notes || "",
    };
  }

  const edit = loadEdit();

  function evaluate(t) {
    const tt = U.clamp(Number(t) || 0, 0, edit.duration);
    const info = U.findShot(edit.cuts, tt);
    const cut = info.shot;
    const prevCut = info.index > 0 ? edit.cuts[info.index - 1] : null;
    const nextCut = info.index >= 0 && info.index + 1 < edit.cuts.length ? edit.cuts[info.index + 1] : null;
    let fade = 1.0;
    if (cut && cut.transition && typeof cut.transition === "object") {
      const td = Number(cut.transition.duration) || 0;
      const elapsed = tt - cut.start;
      if (td > 0 && elapsed < td && (cut.transition.type === "fade_in" || cut.transition.type === "dip")) {
        fade = U.clamp(elapsed / td, 0, 1);
      }
      const rem = cut.end - tt;
      const outD = Number(cut.transition.outDuration) || 0;
      if (outD > 0 && rem < outD) {
        fade = Math.min(fade, U.clamp(rem / outD, 0, 1));
      }
    }
    return {
      t: tt,
      index: info.index,
      cut,
      prevCut,
      nextCut,
      u: info.u,
      localT: cut && cut.hold ? cut.localStart : info.localT,
      shotElapsed: info.shotElapsed ?? 0,
      fade,
      params: cut ? cut.params : {},
      camera: cut ? cut.camera : "default",
      postPreset: cut ? cut.postPreset : "filmic-optical",
      postOverrides: cut ? cut.postOverrides : null,
      overlay: cut ? cut.overlay : null,
    };
  }

  function cutBoundaries() {
    const out = [];
    for (let i = 1; i < edit.cuts.length; i++) {
      out.push({ index: i, t: edit.cuts[i].start, from: edit.cuts[i - 1].id, to: edit.cuts[i].id });
    }
    return out;
  }

  G.CF = G.CF || {};
  G.CF.edit = Object.assign(edit, { evaluate, cutBoundaries, reload: loadEdit });
  // Keep legacy G.CF.score synced with edit.json when no separate score shots are defined.
  G.CF.score = Object.assign(G.CF.score || {}, {
    title: edit.title,
    duration: edit.duration,
    shots: edit.cuts,
  });
})(window);
