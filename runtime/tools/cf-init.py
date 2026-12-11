#!/usr/bin/env python3
"""Initialize a new Cinema Foundry v2 film project from the runtime v4 scaffold."""
import argparse
import json
import os
import shutil
import sys

SCAFFOLD = "/opt/cinema-foundry/scaffold"


def main():
    ap = argparse.ArgumentParser(description="Create a new Cinema Foundry v2 film project.")
    ap.add_argument("dest", help="Destination project directory")
    ap.add_argument("--title", default="Untitled Film")
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--slug", default=None)
    ap.add_argument("--duration", type=float, default=60.0)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--temperament", default="auto")
    ap.add_argument("--audio-mode", default="hybrid", choices=["hybrid", "procedural"])
    ap.add_argument("--pipeline", default="post-stack", choices=["post-stack", "spite"])
    ap.add_argument("--no-three", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    dest = os.path.abspath(args.dest)
    if os.path.exists(dest):
        if not args.force:
            print(f"ERROR: {dest} already exists (pass --force to overwrite)", file=sys.stderr)
            sys.exit(2)
        shutil.rmtree(dest)
    shutil.copytree(SCAFFOLD, dest)
    os.makedirs(os.path.join(dest, "assets"), exist_ok=True)

    slug = args.slug or os.path.basename(dest)
    cfg_path = os.path.join(dest, "film.json")
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    cfg.update({
        "title": args.title,
        "subtitle": args.subtitle,
        "slug": slug,
        "duration_seconds": args.duration,
        "fps": args.fps,
        "temperament": args.temperament,
        "audio_mode": args.audio_mode,
        "include_three": not args.no_three,
        "three_pipeline": args.pipeline,
    })
    json.dump(cfg, open(cfg_path, "w", encoding="utf-8"), indent=2)
    print(f"Initialized Cinema Foundry v2 project at {dest} (slug={slug}, duration={args.duration}s, pipeline={args.pipeline}, three={not args.no_three})")


if __name__ == "__main__":
    main()
