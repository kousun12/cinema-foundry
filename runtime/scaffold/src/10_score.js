// Cinema Foundry v4 Metadata & Legacy Score Shim (10_score.js)
// Edit timing lives in src/edit.json (loaded by 15_edit.js).
(function (G) {
  "use strict";
  const meta = G.__FILM_META__ || {};
  G.CF = G.CF || {};
  G.CF.score = {
    title: meta.title || "Untitled Cinema Foundry Film",
    subtitle: meta.subtitle || "",
    duration: Number(meta.duration) || 60,
    fps: Number(meta.fps) || 24,
    shots: [],
  };
})(window);
