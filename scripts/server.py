#!/usr/bin/env python3
"""
FastAPI backend for the Dual-Perspective Suspended Anamorphic Installation Studio.

Serves:
  - /                    -> web/index.html (Interactive Three.js UI)
  - /assets/...          -> CC0 3D models & silhouettes
  - /output/...          -> layout.json, renders, rigging_plan.csv
  - GET  /api/layout     -> current layout.json (auto-solves default if missing)
  - GET  /api/catalog    -> CC0 flea-market asset catalog
  - POST /api/solve      -> upload Image A & B (optional) + params -> solves layout + updates CSV
  - GET  /api/rigging.csv -> download rigging_plan.csv
  - GET  /api/status     -> server capabilities (blender available? renders present?)
  - POST /api/render     -> runs headless Blender Cycles CPU render (when Blender 4.2 is available)
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import importlib.util

def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

solver_mod = _load_mod("solve_layout_mod", SCRIPTS_DIR / "01_solve_layout.py")
rigging_mod = _load_mod("export_rigging_mod", SCRIPTS_DIR / "03_export_rigging.py")

ASSETS_DIR = ROOT / "assets"
SILHOUETTES_DIR = ASSETS_DIR / "silhouettes"
MODELS_DIR = ASSETS_DIR / "models"
OUTPUT_DIR = ROOT / "output"
RENDERS_DIR = OUTPUT_DIR / "renders"
WEB_DIR = ROOT / "web"

LAYOUT_PATH = OUTPUT_DIR / "layout.json"
RIGGING_CSV = OUTPUT_DIR / "rigging_plan.csv"
CATALOG_PATH = MODELS_DIR / "catalog.json"

STATE = {
    "view_a_path": SILHOUETTES_DIR / "view_a.png",
    "view_b_path": SILHOUETTES_DIR / "view_b.png",
    "rendering": False,
}


def find_working_blender() -> Optional[str]:
    """Return path to a working Blender 4.x executable, or None if unavailable/unsupported CPU."""
    candidates = [
        os.environ.get("BLENDER_BIN", ""),
        str(Path.home() / ".local" / "opt" / "blender" / "blender"),
        str(Path.home() / "opt" / "blender" / "blender"),
        shutil.which("blender") or "",
    ]
    for c in candidates:
        if not c or not Path(c).exists():
            continue
        try:
            r = subprocess.run([c, "--version"], capture_output=True, text=True, timeout=5)
            if r.returncode == 0 and "Blender" in r.stdout:
                return c
        except Exception:
            continue
    return None


BLENDER_BIN = find_working_blender()

app = FastAPI(title="The Sum of Our Pieces — Anamorphic Studio")

ASSETS_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
RENDERS_DIR.mkdir(parents=True, exist_ok=True)

app.mount("/assets", StaticFiles(directory=str(ASSETS_DIR)), name="assets")
app.mount("/output", StaticFiles(directory=str(OUTPUT_DIR)), name="output")


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/status")
def api_status():
    renders = {}
    for key in ("view_a", "view_b", "walkthrough"):
        p = RENDERS_DIR / f"{key}.png"
        if p.exists():
            renders[key] = f"/output/renders/{key}.png?t={int(p.stat().st_mtime)}"
    return {
        "blender_available": BLENDER_BIN is not None,
        "blender_bin": BLENDER_BIN,
        "rendering": STATE["rendering"],
        "renders": renders,
        "active_view_a": f"/assets/silhouettes/{STATE['view_a_path'].name}",
        "active_view_b": f"/assets/silhouettes/{STATE['view_b_path'].name}",
    }


@app.get("/api/catalog")
def api_catalog():
    if CATALOG_PATH.exists():
        with open(CATALOG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"assets": []}


@app.get("/api/layout")
def api_layout():
    if not LAYOUT_PATH.exists():
        result = solver_mod.solve_layout(
            view_a_path=STATE["view_a_path"],
            view_b_path=STATE["view_b_path"],
            num_objects=300,
        )
        with open(LAYOUT_PATH, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        rigging_mod.export_rigging_csv(LAYOUT_PATH, RIGGING_CSV)
        return result

    with open(LAYOUT_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@app.post("/api/solve")
async def api_solve(
    image_a: Optional[UploadFile] = File(None),
    image_b: Optional[UploadFile] = File(None),
    reset_images: bool = Form(False),
    count: int = Form(300),
    clearance: float = Form(0.24),
    sculpture_size: float = Form(4.6),
    walkway_enabled: bool = Form(True),
    walkway_width: float = Form(1.2),
    walkway_height: float = Form(2.1),
    threshold_a: int = Form(128),
    threshold_b: int = Form(128),
    invert_a: bool = Form(False),
    invert_b: bool = Form(False),
    seed: int = Form(42),
):
    SILHOUETTES_DIR.mkdir(parents=True, exist_ok=True)

    if reset_images:
        STATE["view_a_path"] = SILHOUETTES_DIR / "view_a.png"
        STATE["view_b_path"] = SILHOUETTES_DIR / "view_b.png"

    if image_a and image_a.filename:
        ext = Path(image_a.filename).suffix.lower() or ".png"
        dest_a = SILHOUETTES_DIR / f"uploaded_a_{int(time.time() * 1000)}{ext}"
        with open(dest_a, "wb") as f:
            f.write(await image_a.read())
        STATE["view_a_path"] = dest_a

    if image_b and image_b.filename:
        ext = Path(image_b.filename).suffix.lower() or ".png"
        dest_b = SILHOUETTES_DIR / f"uploaded_b_{int(time.time() * 1000)}{ext}"
        with open(dest_b, "wb") as f:
            f.write(await image_b.read())
        STATE["view_b_path"] = dest_b

    count = max(20, min(2200, int(count)))
    clearance = max(0.08, min(0.8, float(clearance)))
    sculpture_size = max(2.0, min(5.4, float(sculpture_size)))

    try:
        result = solver_mod.solve_layout(
            view_a_path=STATE["view_a_path"],
            view_b_path=STATE["view_b_path"],
            num_objects=count,
            min_clearance=clearance,
            sculpture_size=sculpture_size,
            walkway_enabled=walkway_enabled,
            walkway_width=walkway_width,
            walkway_height=walkway_height,
            threshold_a=threshold_a,
            threshold_b=threshold_b,
            invert_a=invert_a,
            invert_b=invert_b,
            seed=seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    with open(LAYOUT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    rigging_mod.export_rigging_csv(LAYOUT_PATH, RIGGING_CSV)

    return JSONResponse(result)


@app.get("/api/rigging.csv")
def api_rigging_csv():
    if not LAYOUT_PATH.exists():
        raise HTTPException(status_code=404, detail="No layout solved yet.")
    rigging_mod.export_rigging_csv(LAYOUT_PATH, RIGGING_CSV)
    return FileResponse(
        RIGGING_CSV,
        media_type="text/csv",
        filename="rigging_plan.csv",
    )


@app.post("/api/render")
def api_render(samples: int = Form(48), res: int = Form(768)):
    if not BLENDER_BIN:
        raise HTTPException(
            status_code=501,
            detail=(
                "Blender 4.2 is not runnable on this host (CPU lacks SSE4.2). "
                "Run './scripts/render_local.sh' on your laptop to render Cycles stills."
            ),
        )
    if STATE["rendering"]:
        raise HTTPException(status_code=409, detail="A Cycles render is already in progress.")
    if not LAYOUT_PATH.exists():
        raise HTTPException(status_code=400, detail="Solve a layout first.")

    STATE["rendering"] = True
    try:
        cmd = [
            BLENDER_BIN,
            "--background",
            "--python",
            str(SCRIPTS_DIR / "02_build_scene.py"),
            "--",
            "--layout",
            str(LAYOUT_PATH),
            "--samples",
            str(max(16, min(256, samples))),
            "--res",
            str(max(320, min(1920, res))),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            raise HTTPException(status_code=500, detail=f"Blender render failed: {r.stderr[-400:]}")
    finally:
        STATE["rendering"] = False

    return api_status()


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
