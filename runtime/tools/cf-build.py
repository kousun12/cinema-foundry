#!/usr/bin/env python3
"""Cinema Foundry v2 single-file HTML builder (runtime v4).

Bundles tree-shaken ESM three@0.187.0 (+ addons / 5-preset PostStack or optional MIT spite Pipeline)
via esbuild ONLY when include_three is true (0 bytes for pure 2D/GLSL/SVG films).
Inlines requested latin WOFF2 fonts, src/edit.json, src/audio_grid.json, src/assets.json
(plus optional src/embed.json file entries as base64 data URIs), verifies JS syntax,
and checks HTML byte budget (default 5 MB soft warning / 15 MB hard cap).
"""
import argparse
import base64
import glob
import json
import mimetypes
import os
import subprocess
import sys
import tempfile

RUNTIME_ROOT = "/opt/cinema-foundry"
ESBUILD = os.path.join(RUNTIME_ROOT, "node_modules", ".bin", "esbuild")
LIB_DIR = os.path.join(RUNTIME_ROOT, "lib")
FONTS_DIR = os.path.join(RUNTIME_ROOT, "fonts")
SPITE_REF = os.path.join(RUNTIME_ROOT, "refs", "spite-codevember-2026")
MRDOOB_REF = os.path.join(RUNTIME_ROOT, "refs", "mrdoob-codevember-2026")
TTILLBERG_REF = os.path.join(RUNTIME_ROOT, "refs", "ttillberg-codevember-2026")
CACHE_DIR = "/tmp/cf-three-cache"


def load_text(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def safe_script(text):
    return text.replace("</script>", "<\\/script>").replace("</SCRIPT>", "<\\/SCRIPT>")


def build_esbuild_bundle(entry_path, *, minify=True, cache_key=None):
    os.makedirs(CACHE_DIR, exist_ok=True)
    out_file = os.path.join(CACHE_DIR, f"{cache_key}.js") if cache_key else None
    if out_file and os.path.exists(out_file) and os.path.getmtime(out_file) >= os.path.getmtime(entry_path):
        return load_text(out_file)
    tmp_out = out_file or tempfile.mktemp(suffix=".cf.js")
    cmd = [
        ESBUILD,
        entry_path,
        "--bundle",
        "--format=iife",
        "--target=es2022",
        f"--outfile={tmp_out}",
        f"--alias:cf-three={os.path.join(LIB_DIR, 'cf-three.mjs')}",
        f"--alias:cf-spite={os.path.join(LIB_DIR, 'cf-spite-bridge.mjs')}",
        f"--alias:spite-modules={os.path.join(SPITE_REF, 'modules')}",
        f"--alias:shaders={os.path.join(SPITE_REF, 'shaders')}",
        f"--alias:third_party/UltraHDRLoader.js=three/addons/loaders/UltraHDRLoader.js",
        f"--alias:mrdoob-refs={MRDOOB_REF}",
        f"--alias:ttillberg-refs={TTILLBERG_REF}",
    ]
    if minify:
        cmd.append("--minify")
    env = os.environ.copy()
    env["NODE_PATH"] = os.path.join(RUNTIME_ROOT, "node_modules")
    res = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"ESBUILD FAILED for {entry_path}:\n{res.stderr}", file=sys.stderr)
        sys.exit(1)
    try:
        return load_text(tmp_out)
    finally:
        if not out_file and os.path.exists(tmp_out):
            os.unlink(tmp_out)


def build_fonts_css(requested_families):
    manifest_path = os.path.join(FONTS_DIR, "manifest.json")
    if not requested_families or not os.path.exists(manifest_path):
        return "", 0
    wanted = {f.strip().lower() for f in requested_families}
    manifest = json.load(open(manifest_path, encoding="utf-8"))
    blocks = []
    total_bytes = 0
    for entry in manifest:
        if entry["family"].lower() not in wanted:
            continue
        fp = os.path.join(FONTS_DIR, entry["file"])
        if not os.path.exists(fp):
            continue
        raw = open(fp, "rb").read()
        total_bytes += len(raw)
        b64 = base64.b64encode(raw).decode("ascii")
        blocks.append(
            f'@font-face{{font-family:"{entry["family"]}";font-weight:{entry["weight"]};'
            f'font-style:{entry["style"]};font-display:block;'
            f'src:url("data:font/woff2;base64,{b64}") format("woff2");}}'
        )
    return "\n".join(blocks), total_bytes


def file_to_data_uri(path, explicit_mime=None):
    mime = explicit_mime
    if not mime:
        ext = os.path.splitext(path)[1].lower()
        mime = {
            ".mp3": "audio/mpeg",
            ".wav": "audio/wav",
            ".ogg": "audio/ogg",
            ".webp": "image/webp",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".glb": "model/gltf-binary",
            ".hdr": "application/octet-stream",
            ".exr": "application/octet-stream",
            ".svg": "image/svg+xml",
        }.get(ext) or mimetypes.guess_type(path)[0] or "application/octet-stream"
    raw = open(path, "rb").read()
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii"), len(raw)


def load_embedded_assets(proj, src_dir):
    assets = {"audio": {}, "images": {}, "models": {}, "hdris": {}, "data": {}}
    assets_json = os.path.join(src_dir, "assets.json")
    if os.path.exists(assets_json):
        loaded = json.load(open(assets_json, encoding="utf-8"))
        for bucket in assets:
            if isinstance(loaded.get(bucket), dict):
                assets[bucket].update(loaded[bucket])
    # src/embed.json maps bucket -> { key: { path, mime?, paddingSec?, sha256?, motivation? } | "rel/path" }
    embed_json = os.path.join(src_dir, "embed.json")
    total_raw = 0
    if os.path.exists(embed_json):
        spec = json.load(open(embed_json, encoding="utf-8"))
        for bucket in assets:
            entries = spec.get(bucket)
            if not isinstance(entries, dict):
                continue
            for key, item in entries.items():
                rel = item if isinstance(item, str) else item["path"]
                fp = rel if os.path.isabs(rel) else os.path.join(proj, rel)
                if not os.path.exists(fp):
                    print(f"ERROR: embedded asset missing: {bucket}.{key} -> {fp}", file=sys.stderr)
                    sys.exit(2)
                mime = item.get("mime") if isinstance(item, dict) else None
                uri, sz = file_to_data_uri(fp, mime)
                total_raw += sz
                if isinstance(item, dict):
                    meta = {k: v for k, v in item.items() if k != "path"}
                    meta["dataUri"] = uri
                    meta["bytes"] = sz
                    assets[bucket][key] = meta
                else:
                    assets[bucket][key] = uri
    return assets, total_raw


def main():
    ap = argparse.ArgumentParser(description="Build a single-file Cinema Foundry v2 HTML film.")
    ap.add_argument("--project", default=".", help="Project root containing film.json and src/")
    ap.add_argument("--out", default=None, help="Output HTML path (default: <project>/dist/film.html)")
    ap.add_argument("--no-three", action="store_true", help="Exclude Three.js (0 bytes)")
    ap.add_argument("--no-minify", action="store_true", help="Skip esbuild minification for debugging")
    ap.add_argument("--soft-mb", type=float, default=None, help="Override soft HTML size warning (MB)")
    ap.add_argument("--hard-mb", type=float, default=None, help="Override hard HTML size cap (MB)")
    ap.add_argument("--check", action="store_true", help="Run node --check on numbered app JS")
    ap.add_argument("--json", action="store_true", help="Emit JSON build report")
    args = ap.parse_args()

    proj = os.path.abspath(args.project)
    src_dir = os.path.join(proj, "src")
    shell_path = os.path.join(src_dir, "shell.html")
    if not os.path.exists(shell_path):
        print(f"ERROR: missing {shell_path}", file=sys.stderr)
        sys.exit(2)

    out_path = args.out or os.path.join(proj, "dist", "film.html")
    if not os.path.isabs(out_path):
        out_path = os.path.join(proj, out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    cfg_path = os.path.join(proj, "film.json")
    cfg = json.load(open(cfg_path, encoding="utf-8")) if os.path.exists(cfg_path) else {}

    use_three = (not args.no_three) and bool(cfg.get("include_three", True))
    pipeline_kind = cfg.get("three_pipeline", "post-stack")
    custom_three = os.path.join(src_dir, "three_entry.mjs")

    three_js = ""
    three_label = "none"
    if os.path.exists(custom_three):
        three_js = safe_script(build_esbuild_bundle(custom_three, minify=not args.no_minify))
        three_label = "custom-esm"
    elif use_three:
        if pipeline_kind == "spite":
            entry = os.path.join(LIB_DIR, "cf-spite-bridge.mjs")
            ck = "cf-spite-r187-min" if not args.no_minify else "cf-spite-r187"
            three_label = "r187+spite-pipeline"
        else:
            entry = os.path.join(LIB_DIR, "cf-three.mjs")
            ck = "cf-three-r187-min" if not args.no_minify else "cf-three-r187"
            three_label = "r187+post-stack"
        three_js = safe_script(build_esbuild_bundle(entry, minify=not args.no_minify, cache_key=ck))

    esm_entry = os.path.join(src_dir, "main.mjs")
    js_files = sorted(glob.glob(os.path.join(src_dir, "[0-9][0-9]_*.js")))
    if not js_files and not os.path.exists(esm_entry):
        print(f"ERROR: no numbered src/NN_*.js files (or src/main.mjs) in {src_dir}", file=sys.stderr)
        sys.exit(2)

    parts = []
    for jf in js_files:
        rel = os.path.relpath(jf, proj)
        parts.append(f"// ===== {rel} =====\n" + load_text(jf))
    if os.path.exists(esm_entry):
        parts.append("// ===== src/main.mjs (esbuild) =====\n" + build_esbuild_bundle(esm_entry, minify=not args.no_minify))
    code_bundle = "\n\n".join(parts)

    if args.check:
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
            tf.write(code_bundle)
            tmp_js = tf.name
        try:
            res = subprocess.run(["node", "--check", tmp_js], capture_output=True, text=True)
            if res.returncode != 0:
                print("SYNTAX CHECK FAILED:\n" + res.stderr, file=sys.stderr)
                sys.exit(1)
        finally:
            os.unlink(tmp_js)

    # Embedded JSON records (edit.json, audio_grid.json, assets)
    embed_stmts = []
    edit_path = os.path.join(src_dir, "edit.json")
    edit_data = json.load(open(edit_path, encoding="utf-8")) if os.path.exists(edit_path) else None
    if edit_data is not None:
        embed_stmts.append("window.__EDIT__=" + json.dumps(edit_data, ensure_ascii=False, separators=(",", ":")) + ";")
    grid_path = os.path.join(src_dir, "audio_grid.json")
    if os.path.exists(grid_path):
        grid_data = json.load(open(grid_path, encoding="utf-8"))
        embed_stmts.append("window.__AUDIO_GRID__=" + json.dumps(grid_data, ensure_ascii=False, separators=(",", ":")) + ";")
    assets, assets_raw_bytes = load_embedded_assets(proj, src_dir)
    if any(assets[b] for b in assets):
        embed_stmts.append("window.__ASSETS__=" + json.dumps(assets, ensure_ascii=False, separators=(",", ":")) + ";")
    embed_js = safe_script("\n".join(embed_stmts))

    fonts_css, fonts_bytes = build_fonts_css(cfg.get("fonts", []))
    css_path = os.path.join(src_dir, "style.css")
    css_text = load_text(css_path) if os.path.exists(css_path) else ""

    title = cfg.get("title", edit_data.get("title") if edit_data else "Untitled Cinema Foundry Film")
    subtitle = cfg.get("subtitle", "")
    duration = (edit_data.get("duration") if edit_data and "duration" in edit_data else None) or cfg.get("duration_seconds", 60)
    fps = (edit_data.get("fps") if edit_data and "fps" in edit_data else None) or cfg.get("fps", 24)
    meta_json = json.dumps({
        "title": title,
        "subtitle": subtitle,
        "slug": cfg.get("slug", os.path.basename(proj)),
        "version": cfg.get("version", "cinema-foundry@2"),
        "duration": duration,
        "fps": fps,
        "aspect": cfg.get("aspect", "16:9"),
        "mode": cfg.get("mode", "hybrid"),
        "temperament": cfg.get("temperament", "auto"),
        "audio_mode": cfg.get("audio_mode", "hybrid"),
        "three": three_label,
        "catalog_primitives": cfg.get("catalog_primitives", []),
    }, ensure_ascii=False)

    html = load_text(shell_path)
    html = html.replace("/*__FONTS__*/", fonts_css)
    html = html.replace("/*__STYLE__*/", css_text)
    html = html.replace("__FILM_TITLE__", str(title).replace("<", "&lt;").replace(">", "&gt;"))
    html = html.replace("__FILM_SUBTITLE__", str(subtitle).replace("<", "&lt;").replace(">", "&gt;"))
    html = html.replace("/*__FILM_META__*/", f"window.__FILM_META__ = {safe_script(meta_json)};")
    html = html.replace("/*__EMBED_DATA__*/", embed_js)
    html = html.replace("/*__THREE__*/", three_js)
    html = html.replace("/*__CODE__*/", safe_script(code_bundle))

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)

    total_bytes = os.path.getsize(out_path)
    total_mb = total_bytes / (1024.0 * 1024.0)
    budget = cfg.get("max_html_mb") if isinstance(cfg.get("max_html_mb"), dict) else {}
    soft_mb = args.soft_mb if args.soft_mb is not None else float(budget.get("soft", 5.0))
    hard_mb = args.hard_mb if args.hard_mb is not None else float(budget.get("hard", 15.0))

    warnings = []
    if total_mb > soft_mb:
        warnings.append(f"HTML size {total_mb:.2f} MB exceeds soft budget ({soft_mb:.2f} MB)")
    report = {
        "ok": total_mb <= hard_mb,
        "out": out_path,
        "bytes": total_bytes,
        "mb": round(total_mb, 3),
        "soft_mb": soft_mb,
        "hard_mb": hard_mb,
        "modules": len(js_files) + (1 if os.path.exists(esm_entry) else 0),
        "three": three_label,
        "three_kb": round(len(three_js.encode("utf-8")) / 1024.0, 1),
        "fonts_kb": round(fonts_bytes / 1024.0, 1),
        "assets_raw_kb": round(assets_raw_bytes / 1024.0, 1),
        "cuts": len(edit_data.get("cuts", [])) if edit_data else 0,
        "warnings": warnings,
    }
    if total_mb > hard_mb:
        report["error"] = f"HTML size {total_mb:.2f} MB exceeds hard budget ({hard_mb:.2f} MB)"
        print(json.dumps(report) if args.json else f"ERROR: {report['error']}", file=sys.stderr)
        sys.exit(3)

    if args.json:
        print(json.dumps(report))
    else:
        wtxt = f" [WARN: {'; '.join(warnings)}]" if warnings else ""
        print(
            f"Built {out_path} ({total_bytes/1024.0:.1f} KiB / {total_mb:.2f} MB, "
            f"{report['modules']} modules, three={three_label} [{report['three_kb']} KiB], "
            f"fonts={report['fonts_kb']} KiB, assets_raw={report['assets_raw_kb']} KiB, cuts={report['cuts']}){wtxt}"
        )


if __name__ == "__main__":
    main()
