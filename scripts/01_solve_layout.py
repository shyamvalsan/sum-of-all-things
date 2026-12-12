#!/usr/bin/env python3
"""
Dual-Perspective Suspended Anamorphic Layout Solver (Mode 1: 90-degree orthogonal).

Takes any two 2D target images (PNG/JPG), converts them to binary silhouettes,
computes the 3D visual hull inside the gallery volume, and uses coverage-guided
greedy selection with 3D collision clearance to place N real flea-market objects
so both View A and View B read clearly.
"""

import argparse
import json
import math
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG = ROOT / "assets" / "models" / "catalog.json"
DEFAULT_VIEW_A = ROOT / "assets" / "silhouettes" / "view_a.png"
DEFAULT_VIEW_B = ROOT / "assets" / "silhouettes" / "view_b.png"
DEFAULT_OUT = ROOT / "output" / "layout.json"


def load_silhouette_mask(
    image_path: Path,
    grid_size: int = 160,
    threshold: int = 128,
    invert: bool = False,
) -> np.ndarray:
    """
    Load any PNG/JPG image and return a square (grid_size, grid_size) boolean mask
    where True = foreground silhouette, row 0 = top of image, col 0 = left.
    """
    img = Image.open(image_path).convert("RGBA")
    arr = np.array(img, dtype=np.uint8)
    alpha = arr[:, :, 3]

    # If the image has meaningful transparency, use alpha as the subject mask
    if alpha.min() < 240 and alpha.mean() < 250:
        mask = alpha >= threshold
        if invert:
            mask = ~mask
    else:
        gray = (
            0.299 * arr[:, :, 0]
            + 0.587 * arr[:, :, 1]
            + 0.114 * arr[:, :, 2]
        )
        # Auto-detect whether border pixels are bright (e.g. black drawing on white paper)
        border = np.concatenate([gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
        light_bg = float(np.median(border)) > 127.5
        if light_bg:
            mask = gray < threshold
        else:
            mask = gray >= threshold
        if invert:
            mask = ~mask

    # Crop to tight bounding box of foreground and pad cleanly to a square with 8% margin
    ys, xs = np.where(mask)
    if len(xs) == 0:
        raise ValueError(f"Silhouette image '{image_path.name}' produced an empty mask. Try adjusting threshold or invert.")

    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    cropped = mask[y0:y1, x0:x1]

    h, w = cropped.shape
    side = max(h, w)
    margin = int(round(side * 0.08))
    canvas_side = side + 2 * margin
    canvas = np.zeros((canvas_side, canvas_side), dtype=np.uint8)
    oy = margin + (side - h) // 2
    ox = margin + (side - w) // 2
    canvas[oy : oy + h, ox : ox + w] = cropped.astype(np.uint8) * 255

    resized = Image.fromarray(canvas, mode="L").resize(
        (grid_size, grid_size), Image.Resampling.BILINEAR
    )
    return np.array(resized, dtype=np.uint8) >= 128


def make_camera_basis(pos: np.ndarray, target: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return orthonormal (right, up, forward) vectors in Z-up world space."""
    forward = target - pos
    forward = forward / np.linalg.norm(forward)
    world_up = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    right = np.cross(forward, world_up)
    right = right / np.linalg.norm(right)
    up = np.cross(right, forward)
    up = up / np.linalg.norm(up)
    return right, up, forward


def project_points(
    points: np.ndarray,
    cam_pos: np.ndarray,
    cam_target: np.ndarray,
    fov_deg: float,
    grid_size: int,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Project (N, 3) world Z-up points onto a square (grid_size x grid_size) image.
    Returns (col_idx, row_idx, depth).
    row 0 = top of image, col 0 = left of image.
    """
    right, up, forward = make_camera_basis(cam_pos, cam_target)
    rel = points - cam_pos[None, :]
    depth = rel @ forward
    x_cam = rel @ right
    y_cam = rel @ up

    half_tan = math.tan(math.radians(fov_deg) * 0.5)
    safe_depth = np.where(depth > 0.1, depth, 0.1)
    ndc_x = x_cam / (safe_depth * half_tan)  # -1 (left) to +1 (right)
    ndc_y = y_cam / (safe_depth * half_tan)  # -1 (bottom) to +1 (top)

    col = ((ndc_x + 1.0) * 0.5) * grid_size
    row = ((1.0 - ndc_y) * 0.5) * grid_size
    return col, row, depth


def solve_layout(
    view_a_path: Path,
    view_b_path: Path,
    num_objects: int = 300,
    min_clearance: float = 0.24,
    sculpture_size: float = 4.6,
    walkway_enabled: bool = True,
    walkway_width: float = 1.2,
    walkway_height: float = 2.1,
    threshold_a: int = 128,
    threshold_b: int = 128,
    invert_a: bool = False,
    invert_b: bool = False,
    seed: int = 42,
    catalog_path: Path = DEFAULT_CATALOG,
) -> dict:
    """Solve 3D suspended layout for Mode 1 (90-degree orthogonal cameras)."""
    t0 = time.time()
    rng = np.random.default_rng(seed)

    # Load CC0 flea-market catalog (fallback to generic placeholders if missing)
    if catalog_path.exists():
        with open(catalog_path, "r", encoding="utf-8") as f:
            catalog = json.load(f).get("assets", [])
    else:
        catalog = []

    if not catalog:
        catalog = [
            {
                "id": "placeholder_box",
                "name": "Placeholder Object",
                "category": "placeholder",
                "gltf_relpath": "",
                "size_m": [0.28, 0.28, 0.28],
                "center_m": [0.0, 0.14, 0.0],
                "max_dim_m": 0.28,
                "top_y_m": 0.28,
            }
        ]

    # Gallery constants (meters, Z-up)
    gallery_length = 16.0
    gallery_width = 6.0
    ceiling_z = 5.5

    # Active hanging volume centered in gallery
    half_xy = min(sculpture_size * 0.5, gallery_width * 0.5 - 0.35)
    z_min = 0.65
    z_max = min(ceiling_z - 0.55, z_min + sculpture_size * 0.94)
    center_z = 0.5 * (z_min + z_max)

    # Symmetric 90-degree orthogonal cameras
    cam_dist = max(6.8, sculpture_size * 1.55)
    eye_z = 1.65
    fov_deg = 42.0
    cam_a_pos = np.array([0.0, -cam_dist, eye_z], dtype=np.float64)
    cam_b_pos = np.array([cam_dist, 0.0, eye_z], dtype=np.float64)
    cam_target = np.array([0.0, 0.0, center_z], dtype=np.float64)

    # Load silhouettes at fine resolution (for hull check) and coarse resolution (for coverage)
    fine_res = 160
    cov_res = 48
    mask_a_fine = load_silhouette_mask(view_a_path, fine_res, threshold_a, invert_a)
    mask_b_fine = load_silhouette_mask(view_b_path, fine_res, threshold_b, invert_b)

    # Distance from boundary (in pixels) so we slightly prefer clean interior points
    dist_a_fine = distance_transform_edt(mask_a_fine)
    dist_b_fine = distance_transform_edt(mask_b_fine)

    # Coarse masks for fast coverage-guided selection
    mask_a_cov = (
        np.array(
            Image.fromarray(mask_a_fine.astype(np.uint8) * 255).resize(
                (cov_res, cov_res), Image.Resampling.BILINEAR
            )
        )
        >= 128
    )
    mask_b_cov = (
        np.array(
            Image.fromarray(mask_b_fine.astype(np.uint8) * 255).resize(
                (cov_res, cov_res), Image.Resampling.BILINEAR
            )
        )
        >= 128
    )

    # Generate dense candidate pool inside the hanging volume
    n_candidates = max(30000, num_objects * 90)
    cand = np.empty((n_candidates, 3), dtype=np.float64)
    cand[:, 0] = rng.uniform(-half_xy, half_xy, n_candidates)
    cand[:, 1] = rng.uniform(-half_xy, half_xy, n_candidates)
    cand[:, 2] = rng.uniform(z_min, z_max, n_candidates)

    # Exclude central walkway corridor along Y axis if enabled
    if walkway_enabled and walkway_width > 0 and walkway_height > 0:
        in_walkway = (np.abs(cand[:, 0]) < walkway_width * 0.5) & (
            cand[:, 2] < walkway_height
        )
        cand = cand[~in_walkway]

    # Project onto both cameras and keep exact visual-hull intersections
    col_a, row_a, depth_a = project_points(cand, cam_a_pos, cam_target, fov_deg, fine_res)
    col_b, row_b, depth_b = project_points(cand, cam_b_pos, cam_target, fov_deg, fine_res)

    ia = np.floor(col_a).astype(np.int32)
    ja = np.floor(row_a).astype(np.int32)
    ib = np.floor(col_b).astype(np.int32)
    jb = np.floor(row_b).astype(np.int32)

    in_bounds = (
        (ia >= 0) & (ia < fine_res) & (ja >= 0) & (ja < fine_res)
        & (ib >= 0) & (ib < fine_res) & (jb >= 0) & (jb < fine_res)
        & (depth_a > 1.0) & (depth_b > 1.0)
    )

    cand = cand[in_bounds]
    ia, ja, depth_a = ia[in_bounds], ja[in_bounds], depth_a[in_bounds]
    ib, jb, depth_b = ib[in_bounds], jb[in_bounds], depth_b[in_bounds]

    in_hull = mask_a_fine[ja, ia] & mask_b_fine[jb, ib]
    hull_pts = cand[in_hull]
    ia, ja, depth_a = ia[in_hull], ja[in_hull], depth_a[in_hull]
    ib, jb, depth_b = ib[in_hull], jb[in_hull], depth_b[in_hull]

    if len(hull_pts) == 0:
        raise ValueError(
            "No 3D intersection found between View A and View B silhouettes. "
            "Check that both silhouettes overlap vertically (same height band)."
        )

    # Interior margin bonus (prevents objects from spilling outside crisp edges)
    interior_score = np.minimum(dist_a_fine[ja, ia], dist_b_fine[jb, ib])
    interior_bonus = np.clip(interior_score / 4.0, 0.25, 1.0)

    # Map hull candidates to coarse coverage grid indices
    scale_c = cov_res / float(fine_res)
    ca = np.clip((ia * scale_c).astype(np.int32), 0, cov_res - 1)
    ra = np.clip((ja * scale_c).astype(np.int32), 0, cov_res - 1)
    cb = np.clip((ib * scale_c).astype(np.int32), 0, cov_res - 1)
    rb = np.clip((jb * scale_c).astype(np.int32), 0, cov_res - 1)

    # Target physical object diameter adapts gently to object count so 250-350 items read clearly
    base_obj_diam = float(np.clip(0.36 * math.sqrt(300.0 / max(num_objects, 40)), 0.18, 0.46))

    # Coverage-guided greedy placement with 3D clearance enforcement
    cov_a = np.zeros((cov_res, cov_res), dtype=np.float32)
    cov_b = np.zeros((cov_res, cov_res), dtype=np.float32)

    yy, xx = np.mgrid[0:cov_res, 0:cov_res]
    half_tan = math.tan(math.radians(fov_deg) * 0.5)

    n_hull = len(hull_pts)
    available = np.ones(n_hull, dtype=bool)
    min_clear_sq = min_clearance * min_clearance
    selected_indices: List[int] = []

    # Pre-generate small random jitter to break ties naturally
    jitter = rng.uniform(0.0, 0.04, size=n_hull).astype(np.float32)

    for _ in range(num_objects):
        if not np.any(available):
            break

        need_a = np.exp(-1.15 * cov_a)
        need_b = np.exp(-1.15 * cov_b)

        na = need_a[ra, ca]
        nb = need_b[rb, cb]
        # Reward covering both views simultaneously + staying cleanly inside edges
        scores = (na + nb + 0.5 * np.minimum(na, nb)) * interior_bonus + jitter
        scores[~available] = -1.0

        best_idx = int(np.argmax(scores))
        if scores[best_idx] < 0.0:
            break

        selected_indices.append(best_idx)
        pt = hull_pts[best_idx]

        # Enforce 3D minimum clearance against all remaining candidates
        diffs = hull_pts - pt[None, :]
        dist_sq = np.einsum("ij,ij->i", diffs, diffs)
        available &= dist_sq >= min_clear_sq

        # Stamp projected object footprint onto both coverage grids
        obj_r = base_obj_diam * 0.5
        px_r_a = max(1.0, (obj_r / (depth_a[best_idx] * half_tan)) * (cov_res * 0.5))
        px_r_b = max(1.0, (obj_r / (depth_b[best_idx] * half_tan)) * (cov_res * 0.5))

        da2 = (xx - ca[best_idx]) ** 2 + (yy - ra[best_idx]) ** 2
        db2 = (xx - cb[best_idx]) ** 2 + (yy - rb[best_idx]) ** 2
        cov_a += np.exp(-da2 / (2.0 * (px_r_a * 0.85) ** 2)).astype(np.float32)
        cov_b += np.exp(-db2 / (2.0 * (px_r_b * 0.85) ** 2)).astype(np.float32)

    # Assign real CC0 flea-market objects to selected 3D coordinates
    placed_objects = []
    asset_counts: Dict[str, int] = {}

    for i, idx in enumerate(selected_indices):
        pt = hull_pts[idx]
        asset = catalog[int(rng.integers(0, len(catalog)))]
        asset_id = asset["id"]
        asset_counts[asset_id] = asset_counts.get(asset_id, 0) + 1

        # Scale gently toward target object diameter while keeping natural variation
        natural_max = max(float(asset.get("max_dim_m", 0.3)), 0.08)
        target_dim = base_obj_diam * float(rng.uniform(0.82, 1.22))
        scale = float(np.clip(target_dim / natural_max, 0.45, 2.2))

        # Top anchor offset in meters (in glTF Y-up, top is top_y_m - center_y)
        center_m = asset.get("center_m", [0.0, 0.15, 0.0])
        top_y_m = float(asset.get("top_y_m", 0.3))
        top_offset_m = max(0.04, (top_y_m - float(center_m[1])) * scale)
        anchor_z = min(ceiling_z - 0.05, float(pt[2]) + top_offset_m)
        cable_length_m = max(0.05, ceiling_z - anchor_z)

        placed_objects.append(
            {
                "id": f"OBJ_{i + 1:04d}",
                "asset_id": asset_id,
                "asset_name": asset.get("name", asset_id),
                "category": asset.get("category", "misc"),
                "gltf_relpath": asset.get("gltf_relpath", ""),
                "position": [round(float(pt[0]), 4), round(float(pt[1]), 4), round(float(pt[2]), 4)],
                "scale": round(scale, 4),
                "rotation_deg": [
                    round(float(rng.uniform(-14.0, 14.0)), 1),
                    round(float(rng.uniform(-14.0, 14.0)), 1),
                    round(float(rng.uniform(0.0, 360.0)), 1),
                ],
                "top_offset_m": round(top_offset_m, 4),
                "cable_length_m": round(cable_length_m, 4),
                "center_m": center_m,
            }
        )

    # Compute silhouette coverage metrics
    cov_a_pct = (
        100.0 * float(np.sum((cov_a >= 0.45) & mask_a_cov)) / max(1, int(np.sum(mask_a_cov)))
    )
    cov_b_pct = (
        100.0 * float(np.sum((cov_b >= 0.45) & mask_b_cov)) / max(1, int(np.sum(mask_b_cov)))
    )

    elapsed = round(time.time() - t0, 3)

    return {
        "meta": {
            "mode": "orthogonal_90",
            "requested_objects": num_objects,
            "placed_objects": len(placed_objects),
            "hull_candidates": int(n_hull),
            "min_clearance_m": min_clearance,
            "base_object_diam_m": round(base_obj_diam, 3),
            "sculpture_size_m": sculpture_size,
            "coverage_a_pct": round(cov_a_pct, 1),
            "coverage_b_pct": round(cov_b_pct, 1),
            "solve_time_s": elapsed,
            "view_a_file": view_a_path.name,
            "view_b_file": view_b_path.name,
            "walkway": {
                "enabled": walkway_enabled,
                "width_m": walkway_width,
                "height_m": walkway_height,
            },
        },
        "gallery": {
            "length_m": gallery_length,
            "width_m": gallery_width,
            "height_m": ceiling_z,
        },
        "cameras": {
            "view_a": {
                "pos": [round(float(x), 3) for x in cam_a_pos],
                "target": [round(float(x), 3) for x in cam_target],
                "fov_deg": fov_deg,
            },
            "view_b": {
                "pos": [round(float(x), 3) for x in cam_b_pos],
                "target": [round(float(x), 3) for x in cam_target],
                "fov_deg": fov_deg,
            },
            "walkthrough": {
                "pos": [0.0, -5.0, 1.65],
                "target": [0.0, 1.5, 2.3],
                "fov_deg": 55.0,
            },
        },
        "asset_summary": dict(sorted(asset_counts.items(), key=lambda kv: -kv[1])),
        "objects": placed_objects,
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Solve 3D dual-perspective anamorphic layout.")
    p.add_argument("--view-a", type=Path, default=DEFAULT_VIEW_A)
    p.add_argument("--view-b", type=Path, default=DEFAULT_VIEW_B)
    p.add_argument("--count", type=int, default=300)
    p.add_argument("--clearance", type=float, default=0.24)
    p.add_argument("--sculpture-size", type=float, default=4.6)
    p.add_argument("--no-walkway", action="store_true")
    p.add_argument("--walkway-width", type=float, default=1.2)
    p.add_argument("--walkway-height", type=float, default=2.1)
    p.add_argument("--threshold-a", type=int, default=128)
    p.add_argument("--threshold-b", type=int, default=128)
    p.add_argument("--invert-a", action="store_true")
    p.add_argument("--invert-b", action="store_true")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = p.parse_args()

    result = solve_layout(
        view_a_path=args.view_a,
        view_b_path=args.view_b,
        num_objects=args.count,
        min_clearance=args.clearance,
        sculpture_size=args.sculpture_size,
        walkway_enabled=not args.no_walkway,
        walkway_width=args.walkway_width,
        walkway_height=args.walkway_height,
        threshold_a=args.threshold_a,
        threshold_b=args.threshold_b,
        invert_a=args.invert_a,
        invert_b=args.invert_b,
        seed=args.seed,
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    m = result["meta"]
    print(
        f"Solved {m['placed_objects']}/{m['requested_objects']} objects "
        f"(hull={m['hull_candidates']}) in {m['solve_time_s']}s | "
        f"View A coverage={m['coverage_a_pct']}%, View B coverage={m['coverage_b_pct']}%"
    )


if __name__ == "__main__":
    main()
