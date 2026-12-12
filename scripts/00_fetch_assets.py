#!/usr/bin/env python3
"""
Download curated CC0 flea-market 3D models from Poly Haven (1k glTF)
and generate assets/models/catalog.json + default sample silhouettes.
"""

import json
import math
import os
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "assets" / "models"
SILHOUETTES_DIR = ROOT / "assets" / "silhouettes"

# 24 real, hangable, easily flea-market-sourceable CC0 objects from Poly Haven
CURATED_FLEA_MARKET_ASSETS = [
    ("Camera_01", "Vintage Camera", "electronics"),
    ("Lantern_01", "Vintage Lantern", "lighting"),
    ("Ukulele_01", "Ukulele", "music"),
    ("Megaphone_01", "Megaphone", "props"),
    ("alarm_clock_01", "Alarm Clock", "clocks"),
    ("mantel_clock_01", "Mantel Clock", "clocks"),
    ("binoculars", "Binoculars", "optics"),
    ("boombox", "Vintage Boombox", "electronics"),
    ("antique_ceramic_vase_01", "Antique Ceramic Vase", "ceramics"),
    ("brass_pot_01", "Brass Pot", "kitchenware"),
    ("brass_vase_01", "Brass Vase", "ceramics"),
    ("brass_pan_01", "Brass Pan", "kitchenware"),
    ("ceramic_pot", "Ceramic Pot", "ceramics"),
    ("pot_enamel_01", "Enamel Pot", "kitchenware"),
    ("jug_01", "Ceramic Jug", "kitchenware"),
    ("metal_jug", "Metal Jug", "kitchenware"),
    ("oil_tin", "Vintage Oil Tin", "tins"),
    ("small_oil_can_01", "Small Oil Can", "tools"),
    ("decorative_book_set_01", "Vintage Books", "books"),
    ("fancy_picture_frame_01", "Ornate Picture Frame", "frames"),
    ("fishermans_hat", "Fisherman Hat", "apparel"),
    ("rubber_duck_toy", "Rubber Duck", "toys"),
    ("cross_pein_hammer", "Cross-Pein Hammer", "tools"),
    ("handsaw_wood", "Wood Handsaw", "tools"),
]

HEADERS = {"User-Agent": "anamorphic-twin-asset-fetcher/1.0"}


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_file(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as resp:
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        with open(tmp, "wb") as f:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                f.write(chunk)
        tmp.replace(dest)


def compute_gltf_bounds(gltf_path: Path) -> dict:
    """Compute approximate bounding box in meters from glTF POSITION accessors."""
    with open(gltf_path, "r", encoding="utf-8") as f:
        gltf = json.load(f)

    mins = [float("inf")] * 3
    maxs = [float("-inf")] * 3
    found = False

    accessors = gltf.get("accessors", [])
    for mesh in gltf.get("meshes", []):
        for prim in mesh.get("primitives", []):
            pos_idx = prim.get("attributes", {}).get("POSITION")
            if pos_idx is None or pos_idx >= len(accessors):
                continue
            acc = accessors[pos_idx]
            if "min" in acc and "max" in acc and len(acc["min"]) == 3:
                for i in range(3):
                    mins[i] = min(mins[i], float(acc["min"][i]))
                    maxs[i] = max(maxs[i], float(acc["max"][i]))
                found = True

    if not found:
        return {
            "size_m": [0.25, 0.25, 0.25],
            "center_m": [0.0, 0.125, 0.0],
            "max_dim_m": 0.25,
            "top_y_m": 0.25,
        }

    size = [max(0.02, maxs[i] - mins[i]) for i in range(3)]
    center = [(mins[i] + maxs[i]) * 0.5 for i in range(3)]
    return {
        "size_m": [round(s, 4) for s in size],
        "center_m": [round(c, 4) for c in center],
        "max_dim_m": round(max(size), 4),
        "top_y_m": round(maxs[1], 4),
    }


def fetch_single_asset(slug: str, label: str, category: str) -> dict:
    files_info = fetch_json(f"https://api.polyhaven.com/files/{slug}")
    gltf_block = files_info.get("gltf", {})
    # Prefer 1k for fast web loading + low RAM; fall back to 2k if needed
    res = "1k" if "1k" in gltf_block else next(iter(gltf_block.keys()))
    entry = gltf_block[res]["gltf"]

    asset_dir = MODELS_DIR / slug
    gltf_url = entry["url"]
    gltf_filename = os.path.basename(gltf_url)
    gltf_dest = asset_dir / gltf_filename
    download_file(gltf_url, gltf_dest)

    for rel_path, inc in entry.get("include", {}).items():
        download_file(inc["url"], asset_dir / rel_path)

    bounds = compute_gltf_bounds(gltf_dest)
    return {
        "id": slug,
        "name": label,
        "category": category,
        "license": "CC0 1.0 (Poly Haven)",
        "source_url": f"https://polyhaven.com/a/{slug}",
        "gltf_relpath": f"{slug}/{gltf_filename}",
        "resolution": res,
        **bounds,
    }


def generate_default_silhouettes() -> None:
    """Create two crisp default test silhouettes (Eagle & Rooted Tree) if missing."""
    SILHOUETTES_DIR.mkdir(parents=True, exist_ok=True)
    size = 512

    # View A: Soaring Bird / Eagle silhouette (white subject on black background)
    view_a = SILHOUETTES_DIR / "view_a.png"
    if not view_a.exists():
        img = Image.new("L", (size, size), 0)
        d = ImageDraw.Draw(img)
        # Left & right sweeping wings
        left_wing = [
            (256, 220), (190, 155), (105, 95), (38, 82),
            (58, 138), (42, 162), (78, 185), (68, 212),
            (118, 224), (165, 250), (225, 275),
        ]
        right_wing = [(size - x, y) for (x, y) in left_wing]
        d.polygon(left_wing, fill=255)
        d.polygon(right_wing, fill=255)
        # Torso & head
        d.ellipse([216, 175, 296, 335], fill=255)
        d.ellipse([228, 118, 284, 185], fill=255)
        # Beak
        d.polygon([(275, 138), (312, 152), (275, 166)], fill=255)
        # Tail fan
        tail = [(228, 315), (178, 430), (256, 405), (334, 430), (284, 315)]
        d.polygon(tail, fill=255)
        img.save(view_a)

    # View B: Rooted Tree silhouette (white subject on black background)
    view_b = SILHOUETTES_DIR / "view_b.png"
    if not view_b.exists():
        img = Image.new("L", (size, size), 0)
        d = ImageDraw.Draw(img)
        # Canopy puffs
        canopy = [
            (256, 155, 108),
            (168, 195, 82),
            (344, 195, 82),
            (198, 125, 72),
            (314, 125, 72),
            (130, 240, 58),
            (382, 240, 58),
            (256, 225, 92),
        ]
        for cx, cy, r in canopy:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
        # Trunk
        trunk = [(226, 260), (286, 260), (298, 410), (214, 410)]
        d.polygon(trunk, fill=255)
        # Roots
        roots = [
            [(224, 395), (145, 452), (175, 458), (242, 418)],
            [(288, 395), (367, 452), (337, 458), (270, 418)],
            [(244, 405), (220, 462), (250, 462), (258, 415)],
            [(268, 405), (292, 462), (262, 462), (254, 415)],
        ]
        for rpoly in roots:
            d.polygon(rpoly, fill=255)
        img.save(view_b)


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    generate_default_silhouettes()

    catalog = []
    print(f"Fetching {len(CURATED_FLEA_MARKET_ASSETS)} CC0 flea-market 3D models from Poly Haven...")
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {
            pool.submit(fetch_single_asset, slug, label, cat): slug
            for slug, label, cat in CURATED_FLEA_MARKET_ASSETS
        }
        for fut in as_completed(futs):
            slug = futs[fut]
            try:
                info = fut.result()
                catalog.append(info)
                print(f"  [OK] {info['name']} ({slug}) — size {info['size_m']} m")
            except Exception as exc:
                print(f"  [WARN] Failed {slug}: {exc}", file=sys.stderr)

    catalog.sort(key=lambda x: x["id"].lower())
    catalog_path = MODELS_DIR / "catalog.json"
    with open(catalog_path, "w", encoding="utf-8") as f:
        json.dump({"assets": catalog}, f, indent=2)
    print(f"\nSaved {len(catalog)} assets to {catalog_path}")


if __name__ == "__main__":
    main()
