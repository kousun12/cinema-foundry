"""On-demand CC0 asset search, resolution, and SHA-256-pinned materialization for Render Studio v2.

Pure Python stdlib (no third-party packages) so the exact same module runs inside:
- the protected `stage_ops` Function (for Agent-driven search and Stage 4 resolution),
- `scripts/fetch_assets.py` on dev/worker VMs, and
- Blender 5.0.1's bundled Python during `worker_runtime/scene.py` / `stage_sdk.run_scene`.

Supported zero-auth CC0-1.0 providers (strict HTTPS host allowlist on requests and redirects):
- `polyhaven`: textures (~875 PBR kits), HDRIs (~1,003 environments), models (~522 glTF props).
- `ambientcg`: textures (~2,062 PBR material ZIPs with albedo/roughness/normal/metalness/AO).
"""
from __future__ import annotations

import hashlib
import io
import json
import pathlib
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from typing import Any

UA = "cinema-foundry-v2-assets/1.0 (CC0 on-demand asset fetcher)"
VALID_SOURCES = frozenset({"polyhaven", "ambientcg"})
KIND_ALIASES = {
    "texture": "texture",
    "textures": "texture",
    "material": "texture",
    "materials": "texture",
    "pbr": "texture",
    "hdri": "hdri",
    "hdris": "hdri",
    "hdr": "hdri",
    "env": "hdri",
    "environment": "hdri",
    "model": "model",
    "models": "model",
    "prop": "model",
    "props": "model",
    "mesh": "model",
    "gltf": "model",
    "all": "all",
}
EXACT_ALLOWED_HOSTS = frozenset({
    "api.polyhaven.com",
    "dl.polyhaven.org",
    "cdn.polyhaven.org",
    "ambientcg.com",
    "www.ambientcg.com",
})
ALLOWED_HOST_SUFFIXES = (
    ".polyhaven.com",
    ".polyhaven.org",
    ".ambientcg.com",
    ".struffelproductions.com",
)
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
LOCAL_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

_POLYHAVEN_INDEX_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 600.0

_AMBIENTCG_MAP_SUFFIXES = (
    ("_color.", "albedo"),
    ("_roughness.", "roughness"),
    ("_normalgl.", "normal"),
    ("_metalness.", "metallic"),
    ("_ambientocclusion.", "ao"),
    ("_opacity.", "opacity"),
)


def _validate_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https":
        raise ValueError(f"disallowed URL scheme (https required): {url!r}")
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        raise ValueError(f"missing host in URL: {url!r}")
    if host in EXACT_ALLOWED_HOSTS or any(host.endswith(suf) for suf in ALLOWED_HOST_SUFFIXES):
        return url
    raise ValueError(f"disallowed asset host {host!r}; only Poly Haven and ambientCG CC0 hosts are permitted")


class _AllowlistedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        _validate_url(resolved)
        return super().redirect_request(req, fp, code, msg, headers, resolved)


_OPENER = urllib.request.build_opener(_AllowlistedRedirectHandler())


def _http_get_bytes(url: str, *, expected_md5: str | None = None, timeout: float = 60.0, retries: int = 3) -> bytes:
    _validate_url(url)
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with _OPENER.open(req, timeout=timeout) as resp:
                _validate_url(resp.geturl())
                data = resp.read()
            if expected_md5:
                got = hashlib.md5(data).hexdigest()
                if got != expected_md5:
                    raise ValueError(f"md5 mismatch for {url}: {got} != {expected_md5}")
            return data
        except Exception as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"failed to fetch {url}: {last_err}")


def _http_get_json(url: str, *, timeout: float = 25.0) -> dict[str, Any]:
    return json.loads(_http_get_bytes(url, timeout=timeout, retries=2).decode("utf-8"))


def normalize_kind(kind: str | None) -> str:
    raw = (kind or "all").strip().lower()
    if raw not in KIND_ALIASES:
        raise ValueError(f"unsupported asset kind {kind!r}; expected one of texture, hdri, model, all")
    return KIND_ALIASES[raw]


def sanitize_local_id(slug: str, local_id: str | None = None) -> str:
    if local_id is not None:
        lid = local_id.strip().lower()
        if not LOCAL_ID_RE.fullmatch(lid):
            raise ValueError(f"invalid local_id {local_id!r}; must match [a-z0-9][a-z0-9_-]{{0,63}}")
        return lid
    cleaned = re.sub(r"[^a-z0-9_-]+", "_", slug.strip().lower()).strip("_-")
    cleaned = cleaned[:64] or "asset"
    if not cleaned[0].isalnum():
        cleaned = f"a_{cleaned[:62]}"
    return cleaned


def _validate_slug(slug: str) -> str:
    s = (slug or "").strip()
    if not SLUG_RE.fullmatch(s):
        raise ValueError(f"invalid asset slug: {slug!r}")
    return s


def _safe_rel_path(rel_path: str) -> pathlib.PurePosixPath:
    p = pathlib.PurePosixPath(rel_path.replace("\\", "/"))
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise ValueError(f"unsafe relative asset path: {rel_path!r}")
    return p


def _polyhaven_index(ph_type: str) -> dict[str, Any]:
    now = time.monotonic()
    cached = _POLYHAVEN_INDEX_CACHE.get(ph_type)
    if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]
    data = _http_get_json(f"https://api.polyhaven.com/assets?t={ph_type}")
    _POLYHAVEN_INDEX_CACHE[ph_type] = (now, data)
    return data


def _score_polyhaven(slug: str, meta: dict[str, Any], tokens: list[str], category: str | None) -> float | None:
    cats = [str(c).lower() for c in (meta.get("categories") or [])]
    if category and category.lower() not in cats:
        if not any(category.lower() in c for c in cats):
            return None
    slug_l = slug.lower()
    name_l = str(meta.get("name") or slug).lower()
    tags_l = [str(t).lower() for t in (meta.get("tags") or [])]
    dl = int(meta.get("download_count") or 0)
    if not tokens:
        return 1.0 + (dl / 1_000_000.0)
    score = 0.0
    matched = 0
    for tok in tokens:
        t_score = 0.0
        if tok == slug_l:
            t_score = 12.0
        elif tok in slug_l.replace("-", "_").split("_"):
            t_score = 8.0
        elif tok in slug_l:
            t_score = 5.0
        if tok in name_l.split():
            t_score = max(t_score, 7.0)
        elif tok in name_l:
            t_score = max(t_score, 4.5)
        if tok in tags_l:
            t_score = max(t_score, 6.0)
        elif any(tok in t for t in tags_l):
            t_score = max(t_score, 3.0)
        if tok in cats:
            t_score = max(t_score, 5.5)
        elif any(tok in c for c in cats):
            t_score = max(t_score, 2.5)
        if t_score > 0:
            matched += 1
            score += t_score
    if matched == 0:
        return None
    # Reward matching all query words strongly over partial hits
    if matched == len(tokens):
        score += 10.0
    score += min(2.0, dl / 500_000.0)
    return score


def _search_polyhaven(query: str, kind: str, category: str | None, limit: int) -> list[tuple[float, dict[str, Any]]]:
    tokens = [t for t in re.split(r"[^a-z0-9]+", query.lower()) if t]
    type_pairs = [("textures", "texture"), ("hdris", "hdri"), ("models", "model")]
    if kind != "all":
        type_pairs = [(pt, k) for pt, k in type_pairs if k == kind]
    scored: list[tuple[float, dict[str, Any]]] = []
    for ph_type, norm_k in type_pairs:
        idx = _polyhaven_index(ph_type)
        for slug, meta in idx.items():
            sc = _score_polyhaven(slug, meta, tokens, category)
            if sc is None:
                continue
            scored.append((
                sc,
                {
                    "source": "polyhaven",
                    "kind": norm_k,
                    "slug": slug,
                    "suggested_id": sanitize_local_id(slug),
                    "name": meta.get("name") or slug,
                    "license": "CC0-1.0",
                    "categories": list(meta.get("categories") or [])[:8],
                    "tags": list(meta.get("tags") or [])[:12],
                    "download_count": int(meta.get("download_count") or 0),
                    "source_url": f"https://polyhaven.com/a/{slug}",
                    "preview_url": meta.get("thumbnail_url") or f"https://cdn.polyhaven.com/asset_img/thumbs/{slug}.png?width=256",
                },
            ))
    scored.sort(key=lambda x: (-x[0], x[1]["slug"]))
    return scored[:limit]


def _search_ambientcg(query: str, category: str | None, limit: int) -> list[tuple[float, dict[str, Any]]]:
    tokens = [t for t in re.split(r"[^a-z0-9]+", query.lower()) if t]
    base = "https://ambientcg.com/api/v2/full_json"
    def _run(q_str: str, fetch_n: int) -> list[dict[str, Any]]:
        params = {"type": "Material", "limit": str(fetch_n), "include": "tagData,previewData", "sort": "Popular"}
        if q_str:
            params["q"] = q_str
        url = f"{base}?{urllib.parse.urlencode(params)}"
        return list(_http_get_json(url).get("foundAssets") or [])

    q_clean = " ".join(tokens) if tokens else (category or "")
    raw = _run(q_clean, max(limit, 20))
    if not raw and len(tokens) > 1:
        # ambientCG's search requires strict phrase/keyword matches; retry on individual salient words
        seen: set[str] = set()
        for tok in sorted(tokens, key=len, reverse=True)[:2]:
            for item in _run(tok, 25):
                aid = item.get("assetId")
                if aid and aid not in seen:
                    seen.add(aid)
                    raw.append(item)
    scored: list[tuple[float, dict[str, Any]]] = []
    for item in raw:
        slug = item.get("assetId")
        if not slug:
            continue
        disp = str(item.get("displayName") or slug)
        cat = str(item.get("displayCategory") or "")
        tags = [str(t).lower() for t in (item.get("tags") or [])]
        if category and category.lower() not in cat.lower() and category.lower() not in tags:
            continue
        hay = f"{slug.lower()} {disp.lower()} {cat.lower()} {' '.join(tags)}"
        matched = sum(1 for t in tokens if t in hay)
        if tokens and matched == 0:
            continue
        dl = int(item.get("downloadCount") or 0)
        sc = (matched * 6.0) + (10.0 if tokens and matched == len(tokens) else 0.0) + min(2.0, dl / 500_000.0)
        previews = item.get("previewImage") or {}
        prev_url = previews.get("256-PNG") or previews.get("256-JPG-242424") or previews.get("128-PNG")
        scored.append((
            sc,
            {
                "source": "ambientcg",
                "kind": "texture",
                "slug": slug,
                "suggested_id": sanitize_local_id(slug),
                "name": disp,
                "license": "CC0-1.0",
                "categories": [cat] if cat else [],
                "tags": tags[:12],
                "download_count": dl,
                "source_url": item.get("shortLink") or f"https://ambientcg.com/view?id={slug}",
                "preview_url": prev_url,
            },
        ))
    scored.sort(key=lambda x: (-x[0], x[1]["slug"]))
    return scored[:limit]


def search_cc0_assets(
    query: str = "",
    *,
    kind: str = "all",
    source: str = "all",
    category: str | None = None,
    limit: int = 15,
) -> dict[str, Any]:
    norm_kind = normalize_kind(kind)
    src = (source or "all").strip().lower()
    if src not in ("all", "polyhaven", "ambientcg"):
        raise ValueError(f"unsupported source {source!r}; expected all, polyhaven, or ambientcg")
    lim = max(1, min(int(limit), 40))

    combined: list[tuple[float, dict[str, Any]]] = []
    warnings: list[str] = []
    if src in ("all", "polyhaven"):
        try:
            combined.extend(_search_polyhaven(query, norm_kind, category, lim))
        except Exception as exc:
            warnings.append(f"polyhaven search unavailable: {exc}")
    if src in ("all", "ambientcg") and norm_kind in ("all", "texture"):
        try:
            combined.extend(_search_ambientcg(query, category, lim))
        except Exception as exc:
            warnings.append(f"ambientcg search unavailable: {exc}")
    combined.sort(key=lambda x: (-x[0], x[1]["source"], x[1]["slug"]))
    results = [item for _, item in combined[:lim]]
    return {
        "query": query,
        "kind": norm_kind,
        "source": src,
        "category": category,
        "count": len(results),
        "results": results,
        "warnings": warnings,
    }


def _pick_fmt(res_node: dict[str, Any], prefs: tuple[str, ...]) -> tuple[str, dict[str, Any]]:
    for fmt in prefs:
        entry = res_node.get(fmt)
        if isinstance(entry, dict) and entry.get("url"):
            return fmt, entry
    first = next(iter(res_node))
    return first, res_node[first]


def _pick_res(channel_node: dict[str, Any], requested: str | None, prefs: tuple[str, ...]) -> str:
    avail = [k for k, v in channel_node.items() if isinstance(v, dict)]
    if requested:
        if requested in channel_node and isinstance(channel_node[requested], dict):
            return requested
        raise ValueError(f"resolution {requested!r} unavailable; choices={sorted(avail)}")
    for cand in prefs:
        if cand in channel_node and isinstance(channel_node[cand], dict):
            return cand
    if not avail:
        raise ValueError("no downloadable resolutions found")
    return avail[0]


def resolve_cc0_asset(
    source: str,
    kind: str,
    slug: str,
    *,
    local_id: str | None = None,
    resolution: str | None = None,
    tile_meters: float | None = None,
    default_tint: list[float] | None = None,
    metallic: float | None = None,
) -> dict[str, Any]:
    src = (source or "").strip().lower()
    if src not in VALID_SOURCES:
        raise ValueError(f"unsupported source {source!r}; expected one of {sorted(VALID_SOURCES)}")
    norm_kind = normalize_kind(kind)
    if norm_kind == "all":
        raise ValueError("resolve_cc0_asset requires an explicit kind: texture, hdri, or model")
    clean_slug = _validate_slug(slug)
    lid = sanitize_local_id(clean_slug, local_id)

    if src == "polyhaven":
        data = _http_get_json(f"https://api.polyhaven.com/files/{clean_slug}")
        if norm_kind == "texture":
            channel_aliases = (
                ("albedo", ("Diffuse", "diff", "col", "albedo"), ("jpg", "png")),
                ("roughness", ("Rough", "rough", "roughness"), ("jpg", "png")),
                ("normal", ("nor_gl", "Normal", "normal"), ("png", "jpg")),
                ("ao", ("AO", "ao"), ("jpg", "png")),
                ("metallic", ("metal", "metallic", "Metal"), ("jpg", "png")),
            )
            files_out: list[dict[str, Any]] = []
            chosen_res: str | None = None
            avail_res: list[str] = []
            for map_key, aliases, fmt_prefs in channel_aliases:
                ch = next((data[a] for a in aliases if isinstance(data.get(a), dict)), None)
                if ch is None:
                    continue
                if not avail_res:
                    avail_res = sorted(k for k in ch if re.fullmatch(r"\d+k", k))
                res_k = _pick_res(ch, resolution or chosen_res, ("2k", "1k", "4k"))
                if chosen_res is None:
                    chosen_res = res_k
                fmt, entry = _pick_fmt(ch[res_k], fmt_prefs)
                url = _validate_url(entry["url"])
                files_out.append({
                    "map_key": map_key,
                    "rel_path": f"materials/{lid}/{map_key}.{fmt}",
                    "url": url,
                    "md5": entry.get("md5"),
                    "size_bytes": entry.get("size"),
                })
            if not any(f["map_key"] == "albedo" for f in files_out):
                raise RuntimeError(f"polyhaven texture {clean_slug!r} has no albedo/diffuse channel")
            spec: dict[str, Any] = {
                "id": lid,
                "source": "polyhaven",
                "kind": "texture",
                "slug": clean_slug,
                "resolution": chosen_res,
                "available_resolutions": avail_res,
                "license": "CC0-1.0",
                "source_url": f"https://polyhaven.com/a/{clean_slug}",
                "tile_meters": float(tile_meters) if tile_meters is not None else 1.5,
                "files": files_out,
                "total_size_bytes": sum(int(f.get("size_bytes") or 0) for f in files_out),
                "sdk_call": f"load_pbr_material({lid!r}, world_space=True)",
            }
            if default_tint is not None:
                spec["default_tint"] = [float(x) for x in default_tint[:3]]
            if metallic is not None:
                spec["metallic"] = float(metallic)
            return spec

        if norm_kind == "hdri":
            hdri_ch = data.get("hdri")
            if not isinstance(hdri_ch, dict):
                raise RuntimeError(f"polyhaven asset {clean_slug!r} has no hdri entries")
            avail_res = sorted(k for k in hdri_ch if re.fullmatch(r"\d+k", k))
            res_k = _pick_res(hdri_ch, resolution, ("2k", "1k", "4k"))
            fmt, entry = _pick_fmt(hdri_ch[res_k], ("hdr", "exr"))
            url = _validate_url(entry["url"])
            return {
                "id": lid,
                "source": "polyhaven",
                "kind": "hdri",
                "slug": clean_slug,
                "resolution": res_k,
                "available_resolutions": avail_res,
                "license": "CC0-1.0",
                "source_url": f"https://polyhaven.com/a/{clean_slug}",
                "files": [{
                    "map_key": "hdri",
                    "rel_path": f"hdris/{lid}.{fmt}",
                    "url": url,
                    "md5": entry.get("md5"),
                    "size_bytes": entry.get("size"),
                }],
                "total_size_bytes": int(entry.get("size") or 0),
                "sdk_call": f"apply_light_rig('overcast_gallery', hdri={lid!r})",
            }

        # Poly Haven 3D glTF model
        gltf_root = data.get("gltf")
        if not isinstance(gltf_root, dict):
            raise RuntimeError(f"polyhaven asset {clean_slug!r} has no gltf model entries")
        avail_res = sorted(k for k, v in gltf_root.items() if isinstance(v, dict) and "gltf" in v)
        res_k = _pick_res(gltf_root, resolution, ("1k", "2k", "4k"))
        gltf_node = gltf_root[res_k].get("gltf")
        if not isinstance(gltf_node, dict) or not gltf_node.get("url"):
            raise RuntimeError(f"polyhaven model {clean_slug!r} missing gltf payload at {res_k}")
        main_rel = f"props/{lid}/{clean_slug}_{res_k}.gltf"
        files_out = [{
            "map_key": "entrypoint",
            "rel_path": main_rel,
            "url": _validate_url(gltf_node["url"]),
            "md5": gltf_node.get("md5"),
            "size_bytes": gltf_node.get("size"),
        }]
        for inc_rel, inc in (gltf_node.get("include") or {}).items():
            safe = _safe_rel_path(inc_rel)
            files_out.append({
                "map_key": "include",
                "rel_path": f"props/{lid}/{safe.as_posix()}",
                "url": _validate_url(inc["url"]),
                "md5": inc.get("md5"),
                "size_bytes": inc.get("size"),
            })
        return {
            "id": lid,
            "source": "polyhaven",
            "kind": "model",
            "slug": clean_slug,
            "resolution": res_k,
            "available_resolutions": avail_res,
            "license": "CC0-1.0",
            "source_url": f"https://polyhaven.com/a/{clean_slug}",
            "entrypoint": main_rel,
            "files": files_out,
            "total_size_bytes": sum(int(f.get("size_bytes") or 0) for f in files_out),
            "sdk_call": f"load_glb_prop({lid!r}, location=(0, 0, 0), target_height=1.0)",
        }

    # ambientCG PBR texture ZIP
    if norm_kind != "texture":
        raise ValueError("ambientcg source currently supports kind='texture' only; use source='polyhaven' for hdris and models")
    url = f"https://ambientcg.com/api/v2/full_json?{urllib.parse.urlencode({'id': clean_slug, 'include': 'downloadData,tagData'})}"
    found = list(_http_get_json(url).get("foundAssets") or [])
    if not found:
        raise RuntimeError(f"ambientcg material not found: {clean_slug!r}")
    asset = found[0]
    zips = list(
        (asset.get("downloadFolders") or {})
        .get("default", {})
        .get("downloadFiletypeCategories", {})
        .get("zip", {})
        .get("downloads") or []
    )
    by_attr = {str(z.get("attribute")): z for z in zips if z.get("attribute") and z.get("downloadLink")}
    avail_res = sorted(by_attr.keys())
    chosen = None
    if resolution:
        if resolution in by_attr:
            chosen = resolution
        else:
            raise ValueError(f"ambientcg resolution {resolution!r} unavailable for {clean_slug!r}; choices={avail_res}")
    else:
        for pref in ("2K-JPG", "1K-JPG", "2K-PNG", "1K-PNG", "4K-JPG"):
            if pref in by_attr:
                chosen = pref
                break
        chosen = chosen or (avail_res[0] if avail_res else None)
    if not chosen:
        raise RuntimeError(f"ambientcg material {clean_slug!r} has no downloadable ZIP archive")
    zentry = by_attr[chosen]
    spec = {
        "id": lid,
        "source": "ambientcg",
        "kind": "texture",
        "slug": clean_slug,
        "resolution": chosen,
        "available_resolutions": avail_res,
        "license": "CC0-1.0",
        "source_url": asset.get("shortLink") or f"https://ambientcg.com/view?id={clean_slug}",
        "tile_meters": float(tile_meters) if tile_meters is not None else 1.5,
        "zip_url": _validate_url(zentry["downloadLink"]),
        "total_size_bytes": int(zentry.get("size") or 0),
        "sdk_call": f"load_pbr_material({lid!r}, world_space=True)",
    }
    if default_tint is not None:
        spec["default_tint"] = [float(x) for x in default_tint[:3]]
    if metallic is not None:
        spec["metallic"] = float(metallic)
    return spec


def _hash_rel_files(root: pathlib.Path, rel_paths: list[str]) -> tuple[dict[str, dict[str, Any]], str]:
    per_file: dict[str, dict[str, Any]] = {}
    for rel in sorted(set(rel_paths)):
        data = (root / rel).read_bytes()
        per_file[rel] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    overall = hashlib.sha256(json.dumps(per_file, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return per_file, overall


def _asset_subdir(root: pathlib.Path, kind: str, lid: str) -> pathlib.Path:
    if kind == "texture":
        return root / "materials" / lid
    if kind == "model":
        return root / "props" / lid
    return root / "hdris"


def _existing_matches(root: pathlib.Path, existing: dict[str, Any] | None, req: dict[str, Any], lid: str, norm_kind: str) -> bool:
    if not existing:
        return False
    if existing.get("source") != req["source"] or existing.get("kind") != norm_kind or existing.get("slug") != req["slug"]:
        return False
    if req.get("resolution") and existing.get("resolution") != req["resolution"]:
        return False
    pinned_sha = req.get("sha256")
    if pinned_sha and existing.get("sha256") != pinned_sha:
        return False
    rel_files = list((existing.get("files") or {}).keys())
    if not rel_files:
        return False
    for rel, meta in (existing.get("files") or {}).items():
        p = root / _safe_rel_path(rel).as_posix()
        if not p.is_file():
            return False
        if hashlib.sha256(p.read_bytes()).hexdigest() != meta.get("sha256"):
            return False
    return True


def ensure_piece_assets(requests: list[dict[str, Any]], dest_dir: str | pathlib.Path) -> dict[str, Any]:
    """Deterministically download/verify requested CC0 assets into dest_dir using starter-pack layout.

    Skips network when an asset is already materialized on disk with verified per-file SHA-256 hashes.
    Enforces pinned `sha256` when supplied on a request entry (removing mismatched files on failure).
    """
    root = pathlib.Path(dest_dir)
    root.mkdir(parents=True, exist_ok=True)
    man_path = root / "manifest.json"
    prev = json.loads(man_path.read_text()) if man_path.is_file() else {}
    prev_assets: dict[str, dict[str, Any]] = dict(prev.get("assets") or {})
    materials: dict[str, dict[str, Any]] = dict(prev.get("materials") or {})
    hdris: dict[str, dict[str, Any]] = dict(prev.get("hdris") or {})
    props: dict[str, dict[str, Any]] = dict(prev.get("props") or {})

    seen_ids: set[str] = set()
    active_assets: dict[str, dict[str, Any]] = {}
    fetched_ids: list[str] = []
    reused_ids: list[str] = []

    for req in requests:
        if not isinstance(req, dict):
            raise ValueError("each external_assets entry must be an object")
        src = str(req.get("source") or "").strip().lower()
        norm_kind = normalize_kind(req.get("kind"))
        slug = _validate_slug(str(req.get("slug") or ""))
        lid = sanitize_local_id(slug, req.get("id") or req.get("local_id"))
        if lid in seen_ids:
            raise ValueError(f"duplicate external_assets id: {lid!r}")
        seen_ids.add(lid)

        if _existing_matches(root, prev_assets.get(lid), {**req, "source": src, "slug": slug}, lid, norm_kind):
            active_assets[lid] = prev_assets[lid]
            reused_ids.append(lid)
            continue

        resolved = req if (req.get("files") or req.get("zip_url")) else resolve_cc0_asset(
            src,
            norm_kind,
            slug,
            local_id=lid,
            resolution=req.get("resolution"),
            tile_meters=req.get("tile_meters"),
            default_tint=req.get("default_tint"),
            metallic=req.get("metallic"),
        )
        written_rels: list[str] = []
        target_sub = _asset_subdir(root, norm_kind, lid)
        if norm_kind in ("texture", "model") and target_sub.exists():
            shutil.rmtree(target_sub)

        try:
            if src == "ambientcg":
                zbytes = _http_get_bytes(resolved["zip_url"], timeout=120.0)
                mdir = root / "materials" / lid
                mdir.mkdir(parents=True, exist_ok=True)
                saved_maps: dict[str, str] = {}
                with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
                    for info in zf.infolist():
                        if info.is_dir():
                            continue
                        bname = pathlib.PurePosixPath(info.filename.replace("\\", "/")).name
                        bl = bname.lower()
                        for suffix, map_key in _AMBIENTCG_MAP_SUFFIXES:
                            if suffix in bl and map_key not in saved_maps:
                                ext = pathlib.PurePosixPath(bname).suffix.lower()
                                out_name = f"{map_key}{ext}"
                                (mdir / out_name).write_bytes(zf.read(info))
                                saved_maps[map_key] = out_name
                                written_rels.append(f"materials/{lid}/{out_name}")
                                break
                if "albedo" not in saved_maps:
                    raise RuntimeError(f"ambientcg ZIP for {slug!r} contained no _Color albedo texture")
                kit_meta: dict[str, Any] = {
                    "id": lid,
                    "source": f"ambientcg:{slug}",
                    "source_url": resolved["source_url"],
                    "license": "CC0-1.0",
                    "resolution": resolved["resolution"],
                    "tile_meters": float(req.get("tile_meters", resolved.get("tile_meters", 1.5))),
                    "maps": saved_maps,
                }
                if req.get("default_tint", resolved.get("default_tint")) is not None:
                    kit_meta["default_tint"] = req.get("default_tint", resolved.get("default_tint"))
                if req.get("metallic", resolved.get("metallic")) is not None:
                    kit_meta["metallic"] = float(req.get("metallic", resolved.get("metallic")))
                elif "metallic" in saved_maps:
                    kit_meta["metallic"] = 1.0
                (mdir / "kit.json").write_text(json.dumps(kit_meta, indent=2, sort_keys=True))
                written_rels.append(f"materials/{lid}/kit.json")
                materials[lid] = kit_meta
            else:
                saved_maps = {}
                for fspec in resolved["files"]:
                    safe = _safe_rel_path(fspec["rel_path"]).as_posix()
                    dst = root / safe
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(_http_get_bytes(fspec["url"], expected_md5=fspec.get("md5"), timeout=120.0))
                    written_rels.append(safe)
                    if fspec.get("map_key") and norm_kind == "texture":
                        saved_maps[fspec["map_key"]] = pathlib.PurePosixPath(safe).name
                if norm_kind == "texture":
                    mdir = root / "materials" / lid
                    kit_meta = {
                        "id": lid,
                        "source": f"polyhaven:{slug}",
                        "source_url": resolved["source_url"],
                        "license": "CC0-1.0",
                        "resolution": resolved["resolution"],
                        "tile_meters": float(req.get("tile_meters", resolved.get("tile_meters", 1.5))),
                        "maps": saved_maps,
                    }
                    if req.get("default_tint", resolved.get("default_tint")) is not None:
                        kit_meta["default_tint"] = req.get("default_tint", resolved.get("default_tint"))
                    if req.get("metallic", resolved.get("metallic")) is not None:
                        kit_meta["metallic"] = float(req.get("metallic", resolved.get("metallic")))
                    (mdir / "kit.json").write_text(json.dumps(kit_meta, indent=2, sort_keys=True))
                    written_rels.append(f"materials/{lid}/kit.json")
                    materials[lid] = kit_meta
                elif norm_kind == "hdri":
                    hname = pathlib.PurePosixPath(written_rels[0]).name
                    hdris[lid] = {
                        "id": lid,
                        "file": hname,
                        "source": f"polyhaven:{slug}",
                        "source_url": resolved["source_url"],
                        "license": "CC0-1.0",
                        "resolution": resolved["resolution"],
                    }
                else:
                    entry_rel = resolved.get("entrypoint") or written_rels[0]
                    props[lid] = {
                        "id": lid,
                        "entrypoint": entry_rel,
                        "source": f"polyhaven:{slug}",
                        "source_url": resolved["source_url"],
                        "license": "CC0-1.0",
                        "resolution": resolved["resolution"],
                    }

            per_file, asset_sha = _hash_rel_files(root, written_rels)
            pinned_sha = req.get("sha256")
            if pinned_sha and asset_sha != pinned_sha:
                raise ValueError(f"external_assets {lid!r} sha256 mismatch: got {asset_sha}, expected {pinned_sha}")
            active_assets[lid] = {
                "id": lid,
                "source": src,
                "kind": norm_kind,
                "slug": slug,
                "resolution": resolved["resolution"],
                "license": "CC0-1.0",
                "source_url": resolved["source_url"],
                "sha256": asset_sha,
                "total_bytes": sum(v["bytes"] for v in per_file.values()),
                "files": per_file,
            }
            fetched_ids.append(lid)
        except Exception:
            if norm_kind in ("texture", "model") and target_sub.exists():
                shutil.rmtree(target_sub, ignore_errors=True)
            else:
                for rel in written_rels:
                    (root / rel).unlink(missing_ok=True)
            raise

    all_files: dict[str, dict[str, Any]] = {}
    for entry in active_assets.values():
        all_files.update(entry["files"])
    pack_sha = hashlib.sha256(json.dumps(all_files, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    manifest = {
        "version": "piece-assets-v1",
        "license": "CC0-1.0",
        "piece_assets_sha256": pack_sha,
        "total_assets": len(active_assets),
        "total_files": len(all_files),
        "total_bytes": sum(v["bytes"] for v in all_files.values()),
        "materials": {k: v for k, v in materials.items() if k in active_assets},
        "hdris": {k: v for k, v in hdris.items() if k in active_assets},
        "props": {k: v for k, v in props.items() if k in active_assets},
        "assets": active_assets,
        "files": all_files,
    }
    man_path.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    return {"manifest": manifest, "fetched_ids": fetched_ids, "reused_ids": reused_ids}
