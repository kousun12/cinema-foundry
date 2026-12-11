# Third-Party Notices

Cinema Foundry v2 reuses or references only permissively licensed code and clearly separated clean-room conceptual references.

## 1. Permissively Licensed Code (`code-reusable`)

### `spite/codevember-2026`
- Source: https://github.com/spite/codevember-2026 (pinned commit `561420fe6f303409b08d36eafff3f83d386ac3ff`)
- License: MIT License (code only; all non-MIT third-party assets such as day 19 grinding audio [CC BY-NC 4.0], day 25 skull model [CC BY 4.0], sound packs, and HDRIs are excluded from our stripped runtime reference mirror and never bundled here)
- Notice:
  ```text
  MIT License
  Copyright (c) 2026 Jaume Sanchez
  Permission is hereby granted, free of charge, to any person obtaining a copy
  of this software and associated documentation files (the "Software"), to deal
  in the Software without restriction, including without limitation the rights
  to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
  copies of the Software, and to permit persons to whom the Software is
  furnished to do so, subject to the following conditions:
  The above copyright notice and this permission notice shall be included in all
  copies or substantial portions of the Software.
  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
  IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
  FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
  AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
  LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
  OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
  SOFTWARE.
  ```

### `mrdoob/codevember-2026`
- Source: https://github.com/mrdoob/codevember-2026 (pinned commit `570ce5be4e36445f32e6db4050e525524be7288b`)
- License: MIT License (code only; preview media and external runtime CDN links excluded from stripped runtime mirror)
- Notice: `Copyright (c) 2026 mrdoob` — MIT License (same terms as above).

### `ttillberg/codevember-2026`
- Source: https://github.com/ttillberg/codevember-2026 (pinned commit `6424ea3fd3496804776252d12896f94f2d20b635`)
- License: MIT License (code and docs only; screenshots, process captures, videos, and third-party assets excluded from stripped runtime mirror)
- Notice: `Copyright (c) 2026 Theo Tillberg` — MIT License (same terms as above).

### Runtime npm Dependencies (installed into the `runtime v4` image)
- `three@0.187.0` — MIT License, Copyright © 2010–2026 three.js authors.
- `meshoptimizer@0.25.0` — MIT License, Copyright © 2016–2026 Arseny Kapoulkine.
- `esbuild` — MIT License, Copyright © 2020 Evan Wallace.
- `playwright` — Apache-2.0 License (verification harness only; never bundled into output HTML films).

### Open Fonts (downloaded into `/opt/cinema-foundry/fonts` inside the `runtime v4` image)
- `Instrument Serif` — SIL Open Font License 1.1.
- `EB Garamond` — SIL Open Font License 1.1.
- `IBM Plex Mono` — SIL Open Font License 1.1.
- `Syne` — SIL Open Font License 1.1.

### Dynamic On-Demand CC0 Assets
- Poly Haven (https://polyhaven.com) — CC0 1.0 Universal.
- ambientCG (https://ambientcg.com) — CC0 1.0 Universal.

## 2. Clean-Room Conceptual References (`concept-only`, ZERO code or assets copied)

The following repositories are **not** mirrored into `runtime v4`, and **none** of their source files, shaders, models, audio samples, or images are copied into `kousun12/cinema-foundry` or generated films. Our `catalog/` cites only high-level, non-copyrightable mathematical and architectural ideas:

- `akella/codevember-2026` (https://github.com/akella/codevember-2026, ref `76b88f023cea425efbc528ae25acd90e264e7cf6`) — Upstream code is © 2026 Yuri Artiukh under PolyForm Noncommercial License 1.0.0; personal 3D scans (`akella*.glb`) are excluded from all reuse. Referenced conceptually only.
- `csimpkins22/mechanical-pianist` (https://github.com/csimpkins22/mechanical-pianist, ref `8e397f77b73f32073e00178065ff6584006c70d`) — No upstream license file (all rights reserved). Referenced solely for high-level architectural patterns (pre-solved offline performance → pure `pose(t)` presentation, decoupled director/style layers, geometric clearance checks).
