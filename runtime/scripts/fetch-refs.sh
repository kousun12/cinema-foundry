#!/usr/bin/env bash
# Reproducibly mirrors stripped, code-and-docs-only snapshots of MIT-licensed
# reference repositories at pinned commit SHAs into /opt/cinema-foundry/refs/.
# Binary media, screenshots, audio packs, 3D models, HDRIs, third_party/,
# Ammo/Bullet WASM (modules/physics/), and non-MIT assets are excluded.
set -euo pipefail

DEST="${1:-/opt/cinema-foundry/refs}"
TMP_ROOT="$(mktemp -d)"
trap 'rm -rf "$TMP_ROOT"' EXIT

mkdir -p "$DEST"

fetch_mit_repo() {
  local name="$1" url="$2" sha="$3"
  echo "--- fetching $name @ $sha ---"
  local clone_dir="$TMP_ROOT/$name"
  git init -q "$clone_dir"
  git -C "$clone_dir" remote add origin "$url"
  git -C "$clone_dir" fetch --depth=1 --filter=blob:limit=512k origin "$sha" -q
  git -C "$clone_dir" checkout -q FETCH_HEAD
  python3 - "$name" "$sha" "$url" "$clone_dir" "$DEST/$name" <<'PYCOPY'
import json, os, shutil, sys
name, sha, url, src_root, dst_root = sys.argv[1:6]
if os.path.exists(dst_root):
    shutil.rmtree(dst_root)
os.makedirs(dst_root, exist_ok=True)
ALLOWED_EXT = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".glsl", ".wgsl", ".vert", ".frag", ".md", ".css"}
ALLOWED_NAMES = {"LICENSE", "LICENSE.md", "LICENSE.txt", "README.md", "explainer.html", "package.json"}
SKIP_DIRS = {
    ".git", "node_modules", "third_party", "assets", "screenshots",
    "sounds", "audio", "music", "process", "about", "gallery",
    "explainer", "dist", "public", "textures", "models", "fonts", "videos",
}
SKIP_PREFIXES = ("modules/physics/", "modules/suzanne/")
count = 0
total_bytes = 0
for dirpath, dirnames, filenames in os.walk(src_root):
    rel_dir = os.path.relpath(dirpath, src_root)
    if rel_dir == ".":
        rel_dir = ""
    dirnames[:] = [d for d in sorted(dirnames) if d not in SKIP_DIRS]
    for fn in sorted(filenames):
        rel = f"{rel_dir}/{fn}" if rel_dir else fn
        if any(rel.startswith(p) for p in SKIP_PREFIXES):
            continue
        ext = os.path.splitext(fn)[1].lower()
        if fn in ALLOWED_NAMES or ext in ALLOWED_EXT:
            sp = os.path.join(dirpath, fn)
            sz = os.path.getsize(sp)
            if sz > 512 * 1024:
                continue
            dp = os.path.join(dst_root, rel)
            os.makedirs(os.path.dirname(dp), exist_ok=True)
            shutil.copy2(sp, dp)
            count += 1
            total_bytes += sz
with open(os.path.join(dst_root, "_PROVENANCE.json"), "w", encoding="utf-8") as f:
    json.dump({
        "name": name,
        "url": url,
        "sha": sha,
        "license": "MIT",
        "tier": "code-reusable",
        "files": count,
        "bytes": total_bytes,
        "note": "Stripped code/docs mirror only; third_party, screenshots, audio, models, HDRIs, physics WASM, and media excluded.",
    }, f, indent=2)
print(f"  {name}: {count} files ({total_bytes / 1024:.1f} KiB)")
PYCOPY
  rm -rf "$clone_dir"
}

fetch_mit_repo "spite-codevember-2026" "https://github.com/spite/codevember-2026.git" "561420fe6f303409b08d36eafff3f83d386ac3ff"
fetch_mit_repo "mrdoob-codevember-2026" "https://github.com/mrdoob/codevember-2026.git" "570ce5be4e36445f32e6db4050e525524be7288b"
fetch_mit_repo "ttillberg-codevember-2026" "https://github.com/ttillberg/codevember-2026.git" "6424ea3fd3496804776252d12896f94f2d20b635"
