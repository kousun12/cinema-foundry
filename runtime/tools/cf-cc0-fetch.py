#!/usr/bin/env python3
"""Cinema Foundry v2 lightweight on-demand CC0 asset search, resolve & compact inline packager.

Reuses the allowlisted pure-stdlib Poly Haven & ambientCG CC0-1.0 client (cf_assets_lib.py),
transcodes downloaded PBR maps down to compact WebP (default 512px) for single-file embedding,
records SHA-256 + motivation into src/embed.json & film.json external_assets[].
"""
import argparse
import hashlib
import json
import os
import pathlib
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cf_assets_lib import ensure_piece_assets, resolve_cc0_asset, search_cc0_assets
from PIL import Image


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def pack_texture_dir(src_dir, dst_dir, asset_id, max_dim=512, quality=78):
    os.makedirs(dst_dir, exist_ok=True)
    packed = {}
    for root, _, files in os.walk(src_dir):
        for fn in sorted(files):
            low = fn.lower()
            if not low.endswith((".jpg", ".jpeg", ".png", ".webp")):
                continue
            channel = None
            for key, ch in (
                ("_diff", "albedo"), ("_color", "albedo"), ("albedo", "albedo"),
                ("_rough", "roughness"), ("roughness", "roughness"),
                ("_nor_gl", "normal"), ("_normalgl", "normal"), ("normal", "normal"),
                ("_metal", "metallic"), ("metalness", "metallic"),
                ("_ao", "ao"), ("ambientocclusion", "ao"),
            ):
                if key in low:
                    channel = ch
                    break
            if not channel or channel in packed:
                continue
            sp = os.path.join(root, fn)
            im = Image.open(sp)
            if channel in ("roughness", "metallic", "ao"):
                im = im.convert("L")
            else:
                im = im.convert("RGB")
            if max(im.size) > max_dim:
                im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            out_name = f"{asset_id}_{channel}.webp"
            dp = os.path.join(dst_dir, out_name)
            im.save(dp, "WEBP", quality=quality, method=4)
            packed[channel] = {
                "file": dp,
                "bytes": os.path.getsize(dp),
                "sha256": sha256_file(dp),
                "size": list(im.size),
            }
    return packed


def main():
    ap = argparse.ArgumentParser(description="Search and package lightweight CC0 assets for Cinema Foundry v2.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("search")
    ps.add_argument("query", nargs="?", default="")
    ps.add_argument("--kind", default="all", choices=["all", "texture", "hdri", "model"])
    ps.add_argument("--source", default="all", choices=["all", "polyhaven", "ambientcg"])
    ps.add_argument("--limit", type=int, default=12)

    pr = sub.add_parser("resolve")
    pr.add_argument("source", choices=["polyhaven", "ambientcg"])
    pr.add_argument("kind", choices=["texture", "hdri", "model"])
    pr.add_argument("slug")
    pr.add_argument("--id", dest="local_id", default=None)
    pr.add_argument("--resolution", default="1k")

    pf = sub.add_parser("fetch", help="Download, compact to WebP (for textures), and register in project src/embed.json")
    pf.add_argument("--project", required=True)
    pf.add_argument("source", choices=["polyhaven", "ambientcg"])
    pf.add_argument("kind", choices=["texture", "hdri", "model"])
    pf.add_argument("slug")
    pf.add_argument("--id", dest="local_id", required=True)
    pf.add_argument("--motivation", required=True)
    pf.add_argument("--resolution", default="1k")
    pf.add_argument("--max-dim", type=int, default=512)
    pf.add_argument("--quality", type=int, default=78)
    pf.add_argument("--max-asset-kb", type=int, default=2048)

    args = ap.parse_args()
    if args.cmd == "search":
        print(json.dumps(search_cc0_assets(args.query, kind=args.kind, source=args.source, limit=args.limit), indent=2))
        return
    if args.cmd == "resolve":
        print(json.dumps(resolve_cc0_asset(args.source, args.kind, args.slug, local_id=args.local_id, resolution=args.resolution), indent=2))
        return

    proj = pathlib.Path(args.project).resolve()
    raw_dir = proj / "assets" / "_cc0_raw"
    pack_dir = proj / "assets" / "cc0"
    pack_dir.mkdir(parents=True, exist_ok=True)
    spec = [{"id": args.local_id, "source": args.source, "kind": args.kind, "slug": args.slug, "resolution": args.resolution}]
    res = ensure_piece_assets(spec, raw_dir)
    info = res["manifest"]["assets"][args.local_id.lower()]

    embed_path = proj / "src" / "embed.json"
    embed = json.loads(embed_path.read_text(encoding="utf-8")) if embed_path.exists() else {"audio": {}, "images": {}, "models": {}, "hdris": {}}
    added = {}
    if args.kind == "texture":
        asset_dir = pathlib.Path(info.get("local_dir") or (raw_dir / info["id"]))
        if not asset_dir.exists():
            asset_dir = raw_dir
        packed = pack_texture_dir(str(asset_dir), str(pack_dir), info["id"], max_dim=args.max_dim, quality=args.quality)
        for ch, meta in packed.items():
            key = f"{info['id']}_{ch}"
            rel = os.path.relpath(meta["file"], proj)
            embed.setdefault("images", {})[key] = {"path": rel, "sha256": meta["sha256"], "source": f"{args.source}:{args.slug}", "license": "CC0-1.0", "motivation": args.motivation}
            added[key] = meta
    else:
        src_file = pathlib.Path(info.get("local_path") or "")
        if not src_file.exists():
            matches = list(raw_dir.rglob(f"*{args.slug}*"))
            src_file = next((m for m in matches if m.is_file() and m.suffix.lower() in (".glb", ".gltf", ".hdr", ".exr")), src_file)
        if not src_file.exists():
            raise SystemExit(f"Could not locate downloaded file for {args.slug} in {raw_dir}")
        kb = src_file.stat().st_size / 1024.0
        if kb > args.max_asset_kb:
            raise SystemExit(f"Asset {src_file.name} is {kb:.1f} KiB, exceeding --max-asset-kb={args.max_asset_kb}")
        dst = pack_dir / f"{info['id']}{src_file.suffix.lower()}"
        shutil.copy2(src_file, dst)
        bucket = "models" if args.kind == "model" else "hdris"
        sha = sha256_file(dst)
        embed.setdefault(bucket, {})[info["id"]] = {"path": os.path.relpath(dst, proj), "sha256": sha, "source": f"{args.source}:{args.slug}", "license": "CC0-1.0", "motivation": args.motivation}
        added[info["id"]] = {"file": str(dst), "bytes": dst.stat().st_size, "sha256": sha}

    embed_path.write_text(json.dumps(embed, indent=2) + "\n", encoding="utf-8")
    cfg_path = proj / "film.json"
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        ext = [e for e in (cfg.get("external_assets") or []) if e.get("id") != info["id"]]
        ext.append({"id": info["id"], "source": args.source, "kind": args.kind, "slug": args.slug, "license": "CC0-1.0", "sha256": info.get("sha256"), "motivation": args.motivation})
        cfg["external_assets"] = ext
        cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({"ok": True, "id": info["id"], "source": args.source, "slug": args.slug, "license": "CC0-1.0", "packed": added}, indent=2))


if __name__ == "__main__":
    main()
