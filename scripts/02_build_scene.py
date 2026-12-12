#!/usr/bin/env python3
"""
Headless Blender 4.2 LTS Scene Builder & Cycles CPU Renderer.

Usage:
  blender --background --python scripts/02_build_scene.py -- \
    --layout output/layout.json --samples 64 --res 960
"""

import argparse
import json
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Euler, Vector

ROOT = Path(__file__).resolve().parent.parent


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    p = argparse.ArgumentParser()
    p.add_argument("--layout", type=Path, default=ROOT / "output" / "layout.json")
    p.add_argument("--out-dir", type=Path, default=ROOT / "output" / "renders")
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--res", type=int, default=960)
    p.add_argument("--export-glb", action="store_true")
    p.add_argument("--glb-out", type=Path, default=ROOT / "output" / "scene.glb")
    return p.parse_args(argv)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_material(name: str, color, roughness=0.6, metallic=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if alpha < 1.0:
            bsdf.inputs["Alpha"].default_value = alpha
    return mat


def build_gallery(gallery: dict):
    """Build minimalist gallery floor, back walls, and ceiling steel truss."""
    L = float(gallery.get("length_m", 16.0))
    W = float(gallery.get("width_m", 6.0))
    H = float(gallery.get("height_m", 5.5))

    floor_mat = make_material("GalleryFloor", (0.28, 0.27, 0.26), roughness=0.45)
    wall_mat = make_material("GalleryWall", (0.86, 0.85, 0.83), roughness=0.85)
    truss_mat = make_material("SteelTruss", (0.12, 0.13, 0.14), roughness=0.35, metallic=0.85)

    # Floor
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "Gallery_Floor"
    floor.scale = (W + 12.0, L + 6.0, 1.0)
    floor.data.materials.append(floor_mat)

    # Back wall (+Y, behind sculpture from Camera A)
    bpy.ops.mesh.primitive_plane_add(
        size=1.0, location=(0.0, L * 0.5, H * 0.5), rotation=(math.pi * 0.5, 0.0, 0.0)
    )
    back_wall = bpy.context.active_object
    back_wall.name = "Gallery_Wall_Back"
    back_wall.scale = (W + 12.0, H, 1.0)
    back_wall.data.materials.append(wall_mat)

    # Left wall (-X, behind sculpture from Camera B)
    bpy.ops.mesh.primitive_plane_add(
        size=1.0, location=(-W * 0.5 - 1.5, 0.0, H * 0.5), rotation=(math.pi * 0.5, 0.0, math.pi * 0.5)
    )
    left_wall = bpy.context.active_object
    left_wall.name = "Gallery_Wall_Left"
    left_wall.scale = (L + 6.0, H, 1.0)
    left_wall.data.materials.append(wall_mat)

    # Ceiling steel truss beams at Z = H
    beam_objs = []
    # Longitudinal beams
    for x in (-2.5, -1.25, 0.0, 1.25, 2.5):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, 0.0, H + 0.04))
        b = bpy.context.active_object
        b.scale = (0.06, 6.2, 0.08)
        beam_objs.append(b)
    # Cross beams
    for y in (-3.0, -1.5, 0.0, 1.5, 3.0):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, y, H + 0.04))
        b = bpy.context.active_object
        b.scale = (5.2, 0.06, 0.08)
        beam_objs.append(b)

    bpy.ops.object.select_all(action="DESELECT")
    for b in beam_objs:
        b.select_set(True)
    bpy.context.view_layer.objects.active = beam_objs[0]
    bpy.ops.object.join()
    truss = bpy.context.active_object
    truss.name = "Ceiling_Truss"
    truss.data.materials.append(truss_mat)


def setup_lighting(gallery: dict):
    """Gallery track area lights + clean neutral studio world."""
    H = float(gallery.get("height_m", 5.5))

    world = bpy.data.worlds.new("GalleryWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.78, 0.78, 0.77, 1.0)
        bg.inputs["Strength"].default_value = 0.55

    # Track lights positioned for crisp object modeling from both View A & View B
    lights = [
        ("Track_Key_Front", (2.5, -4.5, H - 0.35), (0.0, 0.0, 2.4), 750.0, 2.2, (1.0, 0.96, 0.90)),
        ("Track_Key_Side", (4.5, 2.5, H - 0.35), (0.0, 0.0, 2.4), 750.0, 2.2, (1.0, 0.97, 0.92)),
        ("Track_Overhead", (0.0, 0.0, H - 0.15), (0.0, 0.0, 0.0), 450.0, 4.0, (0.95, 0.97, 1.0)),
    ]
    for name, loc, target, energy, size, color in lights:
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.energy = energy
        ldata.size = size
        ldata.color = color
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        bpy.context.collection.objects.link(lobj)
        lobj.location = Vector(loc)
        direction = Vector(target) - lobj.location
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def load_asset_templates(models_dir: Path, unique_relpaths: set) -> dict:
    """Import each unique glTF asset once and return a single merged mesh per asset."""
    templates = {}
    for relpath in sorted(unique_relpaths):
        if not relpath:
            continue
        full_path = models_dir / relpath
        if not full_path.exists():
            continue

        before = set(bpy.data.objects)
        try:
            bpy.ops.import_scene.gltf(filepath=str(full_path))
        except Exception as exc:
            print(f"[WARN] Could not import {full_path}: {exc}")
            continue
        after = set(bpy.data.objects)
        imported = list(after - before)
        imported_names = [o.name for o in imported]
        mesh_objs = [o for o in imported if o.type == "MESH"]

        if not mesh_objs:
            for name in imported_names:
                if name in bpy.data.objects:
                    bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
            continue

        # Apply transforms & join all sub-meshes of this asset into one instancable mesh
        bpy.ops.object.select_all(action="DESELECT")
        for o in mesh_objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = mesh_objs[0]
        bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        if len(mesh_objs) > 1:
            bpy.ops.object.join()

        merged = bpy.context.active_object
        # Center mesh geometry around its bounding-box center
        bbox_corners = [Vector(c) for c in merged.bound_box]
        center = sum(bbox_corners, Vector((0, 0, 0))) / 8.0
        for v in merged.data.vertices:
            v.co -= center
        merged.data.update()

        mesh_data = merged.data
        templates[relpath] = mesh_data

        # Remove temporary imported objects (keep mesh_data!)
        for name in imported_names:
            if name in bpy.data.objects:
                bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)

    return templates


def build_objects_and_cables(layout: dict, models_dir: Path):
    """Instance all flea-market objects and generate vertical monofilament cables."""
    objects = layout.get("objects", [])
    ceiling_z = float(layout.get("gallery", {}).get("height_m", 5.5))

    unique_relpaths = {o.get("gltf_relpath", "") for o in objects}
    templates = load_asset_templates(models_dir, unique_relpaths)

    # Fallback cube mesh if any asset failed
    bpy.ops.mesh.primitive_cube_add(size=0.25)
    fallback_obj = bpy.context.active_object
    fallback_mesh = fallback_obj.data
    fallback_mesh.materials.append(make_material("FallbackMat", (0.35, 0.30, 0.25), roughness=0.6))
    bpy.data.objects.remove(fallback_obj, do_unlink=True)

    inst_col = bpy.data.collections.new("Suspended_Objects")
    bpy.context.scene.collection.children.link(inst_col)

    # Build all monofilament cables as one single mesh (fast in Cycles)
    cable_verts = []
    cable_faces = []
    cable_r = 0.0007  # 1.4mm fine monofilament line
    sides = 4

    for obj_info in objects:
        pos = obj_info["position"]
        scale = float(obj_info["scale"])
        rot_deg = obj_info["rotation_deg"]
        relpath = obj_info.get("gltf_relpath", "")

        mesh_data = templates.get(relpath, fallback_mesh)
        ob = bpy.data.objects.new(name=obj_info["id"], object_data=mesh_data)
        ob.location = Vector(pos)
        ob.scale = (scale, scale, scale)
        ob.rotation_euler = Euler(
            (math.radians(rot_deg[0]), math.radians(rot_deg[1]), math.radians(rot_deg[2])),
            "XYZ",
        )
        inst_col.objects.link(ob)

        # Monofilament cable from object top anchor to ceiling_z
        z0 = min(ceiling_z - 0.02, pos[2] + float(obj_info.get("top_offset_m", 0.1)))
        z1 = ceiling_z
        base_idx = len(cable_verts)
        for s in range(sides):
            ang = (2.0 * math.pi * s) / sides
            dx = cable_r * math.cos(ang)
            dy = cable_r * math.sin(ang)
            cable_verts.append((pos[0] + dx, pos[1] + dy, z0))
            cable_verts.append((pos[0] + dx, pos[1] + dy, z1))
        for s in range(sides):
            s_next = (s + 1) % sides
            i0 = base_idx + s * 2
            i1 = base_idx + s * 2 + 1
            i2 = base_idx + s_next * 2 + 1
            i3 = base_idx + s_next * 2
            cable_faces.append((i0, i1, i2, i3))

    cable_mesh = bpy.data.meshes.new("Monofilament_Cables_Mesh")
    cable_mesh.from_pydata(cable_verts, [], cable_faces)
    cable_mesh.update()
    cable_obj = bpy.data.objects.new("Monofilament_Cables", cable_mesh)
    cable_obj.data.materials.append(make_material("Monofilament", (0.75, 0.78, 0.82), roughness=0.25))
    bpy.context.scene.collection.objects.link(cable_obj)


def configure_cycles(samples: int):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.render.image_settings.file_format = "PNG"


def render_view(name: str, cam_cfg: dict, out_path: Path, width: int, height: int):
    cam_data = bpy.data.cameras.new(name=f"Cam_{name}")
    cam_data.lens_unit = "FOV"
    cam_data.sensor_fit = "VERTICAL"
    cam_data.angle = math.radians(float(cam_cfg.get("fov_deg", 42.0)))
    cam_data.clip_start = 0.05
    cam_data.clip_end = 100.0

    cam_obj = bpy.data.objects.new(name=f"Cam_{name}", object_data=cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    cam_obj.location = Vector(cam_cfg["pos"])
    direction = Vector(cam_cfg["target"]) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    scene = bpy.context.scene
    scene.camera = cam_obj
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.filepath = str(out_path)

    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"[RENDER] {name} -> {out_path} ({width}x{height}) in {time.time() - t0:.2f}s")


def main():
    args = parse_args()
    with open(args.layout, "r", encoding="utf-8") as f:
        layout = json.load(f)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    clear_scene()
    build_gallery(layout.get("gallery", {}))
    setup_lighting(layout.get("gallery", {}))
    build_objects_and_cables(layout, ROOT / "assets" / "models")
    configure_cycles(args.samples)

    cams = layout["cameras"]
    render_view("view_a", cams["view_a"], args.out_dir / "view_a.png", args.res, args.res)
    render_view("view_b", cams["view_b"], args.out_dir / "view_b.png", args.res, args.res)
    render_view(
        "walkthrough",
        cams["walkthrough"],
        args.out_dir / "walkthrough.png",
        int(args.res * 1.33),
        int(args.res * 0.75),
    )

    if args.export_glb:
        args.glb_out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.export_scene.gltf(
            filepath=str(args.glb_out),
            export_format="GLB",
            export_draco_mesh_compression_enable=False,
        )
        print(f"[EXPORT] GLB -> {args.glb_out}")


if __name__ == "__main__":
    main()
