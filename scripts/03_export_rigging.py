#!/usr/bin/env python3
"""
Physical Rigging Blueprint Exporter (layout.json -> rigging_plan.csv).
"""

import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def export_rigging_csv(layout_path: Path, out_csv: Path) -> int:
    with open(layout_path, "r", encoding="utf-8") as f:
        layout = json.load(f)

    objects = layout.get("objects", [])
    # Sort row-by-row (along Y, then X) for practical physical ceiling truss rigging
    sorted_objs = sorted(objects, key=lambda o: (round(o["position"][1], 2), round(o["position"][0], 2)))

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "object_id",
        "asset_name",
        "category",
        "ceiling_x_mm",
        "ceiling_y_mm",
        "cable_length_mm",
        "object_z_mm",
        "scale",
        "rotation_deg",
    ]
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for obj in sorted_objs:
            x, y, z = obj["position"]
            writer.writerow(
                {
                    "object_id": obj["id"],
                    "asset_name": obj.get("asset_name", obj["asset_id"]),
                    "category": obj.get("category", "misc"),
                    "ceiling_x_mm": round(x * 1000.0),
                    "ceiling_y_mm": round(y * 1000.0),
                    "cable_length_mm": round(float(obj.get("cable_length_m", 1.0)) * 1000.0),
                    "object_z_mm": round(z * 1000.0),
                    "scale": obj["scale"],
                    "rotation_deg": round(float(obj["rotation_deg"][2]), 1),
                }
            )
    return len(sorted_objs)


def main() -> None:
    p = argparse.ArgumentParser(description="Export rigging_plan.csv from layout.json")
    p.add_argument("--layout", type=Path, default=ROOT / "output" / "layout.json")
    p.add_argument("--out", type=Path, default=ROOT / "output" / "rigging_plan.csv")
    args = p.parse_args()

    count = export_rigging_csv(args.layout, args.out)
    print(f"Exported {count} rigging entries to {args.out}")


if __name__ == "__main__":
    main()
