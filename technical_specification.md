# Technical Specification: Dual-Perspective Suspended Anamorphic Installation

**Project Title:** The Sum of Our Pieces (Digital Twin & Fabrication Pipeline)  
**Target Output:** Interactive WebGL Proof-of-Concept (Three.js), Photorealistic Renders (Blender Cycles), and Physical Rigging Blueprints (CSV/CAD)

---

## 1. Concept & Spatial Requirements

The installation consists of approximately **1,500–2,200 distinct everyday objects** suspended from a ceiling steel truss grid via thin monofilament cables.

* **Gallery Volume:** $16.0\text{m (L)} \times 6.0\text{m (W)} \times 5.5\text{m (H)}$
* **Viewing Point A (Front):** Objects align optically to form **Image A** (e.g., an eagle/bird in flight).
* **Viewing Point B (Alternate Vantage):** Objects align optically to form **Image B** (e.g., a rooted tree).
* **Interior Walkthrough:** Visitors walk along a central path through the suspended volume, experiencing the pieces as individual, recognizable objects in space.

### Geometric Strategy (Solving the Dual-View Constraint)
Because two cameras at $180^\circ$ see mirrored silhouettes, the placement solver will support two configurable modes:
1. **Mode 1 — $90^\circ$ Orthogonal Vantage Points (Recommended for v1):** Camera A (Front) and Camera B (Side) intersect to form a clean 3D visual hull, allowing completely unrelated silhouettes.
2. **Mode 2 — $180^\circ$ Perspective Foreshortening:** Cameras are placed close to the installation bounds so near-field objects dominate one view while receding in the opposite view, paired with two-sided object orientation/coloring.

---

## 2. Compute Environment & Infrastructure

Heavy 3D computation, collision checking, and photorealistic rendering are offloaded to the dedicated VM, while interactive 3D viewing runs locally in the laptop's browser.

* **Host:** Dedicated Linux compute host or local workstation (SSH key-based authentication recommended for remote sync)
* **Hardware:** Multi-core CPU (with SSE4.2+ for Blender 4.x + OIDN), 16–32 GB RAM (No dedicated GPU required)
* **Rendering Strategy:**
  * Run **Blender 4.x Headless** (`blender --background --python ...`)—no GUI/OpenGL required.
  * Use **Cycles (CPU)** with **OpenImageDenoise (OIDN)** enabled at 64–128 samples for fast, clean stills.
  * Avoid EEVEE (requires GPU rasterization).

---

## 3. System Architecture & Pipeline

```text
[2D Silhouettes (PNG)] 
        │
        ▼
[1. Python Placement Solver (VM)] ──► Outputs: layout.json (X, Y, Z, scale, rot, asset_id)
        │
        ├──► [2. Headless Blender Pipeline (VM)]
        │         ├── Generates ceiling truss + monofilament cables
        │         ├── Instances 3D object assets & checks collisions
        │         ├── Renders Cycles CPU stills (View A, View B, Walkthrough)
        │         └── Exports compressed web asset: scene.glb
        │
        ├──► [3. Interactive Web Viewer (Local Laptop)]
        │         └── Three.js app with OrbitControls + "Snap to View A / B" buttons
        │
        └──► [4. Fabrication Exporter (VM)]
                  └── Outputs: rigging_plan.csv (Grid X/Y, Cable Drop Z, Object ID)
```

---

## 4. Directory Structure

```text
sum-of-all-things/
├── assets/
│   ├── silhouettes/          # Input binary/color PNGs (view_a.png, view_b.png)
│   └── models/               # Low-poly & high-poly .glb/.obj everyday objects
├── scripts/
│   ├── 01_solve_layout.py    # 3D point-cloud & visual hull solver
│   ├── 02_build_scene.py     # Headless Blender scene assembly & Cycles render
│   └── 03_export_rigging.py  # Generates CSV ceiling grid & cable lengths
├── output/
│   ├── layout.json           # Master 3D coordinate manifest
│   ├── scene.glb             # Exported 3D twin for Three.js
│   ├── rigging_plan.csv      # Physical installation table
│   └── renders/              # view_a.png, view_b.png, walkthrough.png
└── web/
    └── index.html            # Standalone Three.js interactive viewer
```

---

## 5. Implementation Phases

### Phase 1: VM Setup & Verification
* Configure the compute host (or local machine) with Blender 4.2+ (headless), Python 3, `numpy`, `pillow`, and `scipy`.
* Verify headless Cycles CPU rendering with a 1-second test script.

### Phase 2: Dual-Perspective Math Solver (`01_solve_layout.py`)
* Define exact virtual camera intrinsics (FOV, sensor size, eye-level height $1.65\text{m}$) for Camera A and Camera B.
* Sample candidate $(x, y, z)$ points within the gallery volume, enforcing a minimum clearance radius (e.g., $0.25\text{m}$) and keeping the central floor walkway clear up to $2.2\text{m}$ height.
* Project points onto both image planes, retain valid intersections, and export `layout.json`.

### Phase 3: Headless Blender Assembly (`02_build_scene.py`)
* Read `layout.json` and place instanced placeholders (v1) or 3D scanned everyday objects (v2).
* Automatically generate vertical monofilament lines from each object's top anchor to the $5.5\text{m}$ ceiling grid.
* Set up gallery track lighting, render View A, View B, and Walkthrough stills via Cycles CPU, and export `scene.glb`.

### Phase 4: Interactive Three.js Proof-of-Concept (`web/index.html`)
* Serve the studio web app (e.g., `python3 scripts/server.py`) and open `http://localhost:8000` in your browser.
* Provide smooth camera-tween buttons: **Front View (A)**, **Alternate View (B)**, and **Free Walkthrough**.

### Phase 5: Physical Rigging Export (`03_export_rigging.py`)
* Export `rigging_plan.csv` with columns: `object_id`, `asset_name`, `ceiling_x_mm`, `ceiling_y_mm`, `cable_length_mm`, `rotation_deg`.