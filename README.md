# Sum of All Things

**Interactive Dual-Perspective Suspended Anamorphic Installation Studio** — a digital twin and physical fabrication pipeline for designing suspended 3D sculptures made from everyday flea-market objects.

Upload any two 2D images (**View A** and **View B**), choose how many objects to hang (default **300**, configurable from 50 to 1,000+), and the solver arranges real 3D everyday objects in a $16.0\text{m} \times 6.0\text{m} \times 5.5\text{m}$ gallery volume so that:

- From **Front View (A)**, the suspended pieces optically align into **Image A**.
- From **Side View (B · 90°)**, the exact same pieces align into **Image B**.
- Walking through the **central corridor**, visitors experience individual, recognizable everyday objects suspended on thin monofilament lines.

---

## Features

- **Interactive Web Studio (`Three.js` + `FastAPI`):** Upload any PNG/JPG pair, tune per-image threshold & invert, adjust object count, minimum 3D clearance, sculpture footprint, and central walkway cutout, and inspect the 3D result in under a second.
- **Coverage-Guided 3D Visual Hull Solver:** Computes exact 90° orthogonal perspective visual-hull intersections and greedily maximizes silhouette coverage on both views simultaneously while enforcing 3D collision clearance.
- **Real CC0 Flea-Market 3D Catalog:** Fetches 23 curated, hangable, 100% CC0 public-domain 3D models from [Poly Haven](https://polyhaven.com/models) (vintage lanterns, cameras, ukuleles, brass & ceramic pots/vases/jugs, clocks, oil tins, frames, tools, hats, etc.) and generates a live sourcing breakdown list.
- **Photorealistic Renders (`Blender 4.2+ Cycles CPU`):** Headless scene assembly with ceiling steel truss, monofilament cables, gallery track lighting, and OpenImageDenoise (OIDN) renders for View A, View B, and Walkthrough.
- **Physical Rigging Export (`CSV`):** Row-sorted fabrication table (`rigging_plan.csv`) with ceiling grid coordinates (`mm`), cable drop lengths (`mm`), hanging heights, scales, and rotations.

---

## Prerequisites

- **Python 3.9+**
- **Internet access** (one-time download of ~36 MB of CC0 3D models from Poly Haven, and Three.js ES modules via CDN in the browser)
- **Optional — Blender 4.2 LTS** (for photorealistic Cycles CPU + OIDN renders; requires a CPU with SSE4.2+ support)

---

## Quick Start

### 1. Clone and set up Python environment

```bash
git clone https://github.com/<owner>/sum-of-all-things.git
cd sum-of-all-things

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Fetch CC0 flea-market 3D models & sample silhouettes

```bash
python scripts/00_fetch_assets.py
```

This downloads 23 CC0 1k glTF models (~36 MB total) into `assets/models/`, builds `assets/models/catalog.json`, and generates two default sample silhouettes (`assets/silhouettes/view_a.png` and `view_b.png`).

### 3. Launch the Interactive Studio

```bash
python scripts/server.py
```

Open **`http://localhost:8000`** in your browser.

---

## Using the Studio UI

1. **Upload Target Images:** Click the **View A (Front)** and **View B (90° Side)** cards in the left panel to upload any PNG or JPG (transparent PNGs, dark-on-light drawings, or light-on-dark silhouettes are all supported). Use each image's **Thresh** slider and **Invert** checkbox if needed.
2. **Tune Parameters:**
   - **Number of Objects:** Default `300` (realistic for physical sourcing and rigging).
   - **Min Clearance:** Minimum 3D spacing between objects in meters (default `0.24 m`).
   - **Sculpture Footprint:** Width/depth of the suspended cloud (default `4.6 m`).
   - **Clear Central Walkway:** Keeps a `1.2m × 2.1m` visitor corridor clear through the lower center (toggle off to fill the lower center of a silhouette).
3. **Solve & Inspect:** Click **Solve & Arrange 3D Layout**. Use the bottom bar to smoothly tween between **Front View (A)**, **Side View (B · 90°)**, **Walkthrough**, and **3/4 Overview**, or toggle cables/walkway/gallery walls.
4. **Export Fabrication Blueprint:** Click **Rigging CSV** to download `rigging_plan.csv` and check the **Flea-Market Sourcing List** in the sidebar.
5. **Render Photorealistic Stills:** If Blender 4.2+ is installed on the host, click **Render Blender Cycles Stills** directly in the UI (or see the CLI section below).

---

## Optional: Headless Blender 4.2 LTS Setup & Rendering

Download **Blender 4.2 LTS** from [blender.org](https://download.blender.org/release/Blender4.2/) (Linux x64 tarball) and extract it to `~/.local/opt/blender` (or ensure `blender` is on your `PATH`, or set `BLENDER_BIN=/path/to/blender`).

Render `view_a.png`, `view_b.png`, and `walkthrough.png` from the CLI:

```bash
./scripts/render_local.sh
# Or customize samples and resolution:
SAMPLES=64 RES=960 ./scripts/render_local.sh
```

Outputs are written to `output/renders/`.

---

## CLI Pipeline Usage

Every stage can also be run directly from the command line:

```bash
# 1. Solve a 3D layout from two images
python scripts/01_solve_layout.py \
  --view-a assets/silhouettes/view_a.png \
  --view-b assets/silhouettes/view_b.png \
  --count 300 \
  --clearance 0.24 \
  --out output/layout.json

# 2. Export physical rigging CSV
python scripts/03_export_rigging.py \
  --layout output/layout.json \
  --out output/rigging_plan.csv

# 3. Headless Blender Cycles render (+ optional --export-glb)
blender --background --python scripts/02_build_scene.py -- \
  --layout output/layout.json \
  --samples 64 \
  --res 960
```

### Optional Remote Host Sync

If you run the web UI/solver on a separate Linux server and render locally:

```bash
REMOTE_TARGET="user@host:/path/to/sum-of-all-things/" ./scripts/sync_to_vm.sh
REMOTE_TARGET="user@host:/path/to/sum-of-all-things" ./scripts/render_local.sh
```

---

## Project Structure

```text
sum-of-all-things/
├── README.md
├── requirements.txt
├── technical_specification.md
├── scripts/
│   ├── 00_fetch_assets.py     # Downloads 23 CC0 Poly Haven flea-market 3D models
│   ├── 01_solve_layout.py     # Dual-perspective (90°) coverage-guided 3D solver
│   ├── 02_build_scene.py      # Headless Blender 4.2 Cycles scene & render script
│   ├── 03_export_rigging.py   # Exports millimeter rigging_plan.csv
│   ├── server.py              # FastAPI backend & API
│   ├── sync_to_vm.sh          # Optional rsync helper for remote compute host
│   └── render_local.sh        # Local Blender Cycles render wrapper
├── web/
│   └── index.html             # Standalone Three.js interactive studio UI
├── assets/                    # Generated/downloaded locally (ignored by git)
└── output/                    # Generated layouts, CSVs, and renders (ignored by git)
```

---

## Asset Licensing

All 3D everyday object models fetched by `scripts/00_fetch_assets.py` come from [Poly Haven](https://polyhaven.com/models) under the **CC0 1.0 Universal (Public Domain)** license.
