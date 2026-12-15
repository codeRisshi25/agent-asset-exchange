"""Render a contact sheet of GLBs (sanity check for orientation and look).

    .blender/bin/python assets/render_preview.py [--out assets/preview.png] [--cols 5] glb ...
Defaults to every GLB in assets/catalog. Each model is normalised to a common cell size
and viewed from its front (+Z in glTF) and slightly above.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kit  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("glbs", nargs="*", type=Path)
    ap.add_argument("--out", type=Path, default=HERE / "preview.png")
    ap.add_argument("--cols", type=int, default=5)
    ap.add_argument("--cell", type=int, default=320)
    ap.add_argument("--samples", type=int, default=24)
    args = ap.parse_args(argv)
    glbs = args.glbs or sorted((HERE / "catalog").glob("*.glb"))
    kit.reset()
    scene = bpy.context.scene
    spacing = 2.2
    vspace = 2.7
    cols = args.cols
    rows = math.ceil(len(glbs) / cols)
    for i, path in enumerate(glbs):
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(path))
        new = [o for o in bpy.data.objects if o not in before]
        meshes = [o for o in new if o.type == "MESH"]
        lo, hi = kit.world_bounds(meshes)
        size = max(hi - lo)
        s = 1.7 / size
        root = bpy.data.objects.new(f"root_{i}", None)
        scene.collection.objects.link(root)
        for o in new:
            if o.parent is None:
                o.parent = root
        c, r = i % cols, i // cols
        root.scale = (s, s, s)
        centre = (lo + hi) / 2
        root.location = (c * spacing - centre.x * s, 0 - centre.y * s, -r * vspace - lo.z * s)
        txt = bpy.data.curves.new(f"label_{i}", "FONT")
        txt.body = path.stem
        txt.size = 0.16
        txt.align_x = "CENTER"
        t = bpy.data.objects.new(f"label_{i}", txt)
        t.location = (c * spacing, -1.5, -r * vspace - 0.35)
        t.rotation_euler = (math.radians(90), 0, 0)
        t.data.materials.append(kit.mat("ink"))
        scene.collection.objects.link(t)
    w = (cols - 1) * spacing
    h = (rows - 1) * vspace
    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = max(cols * spacing, rows * vspace)
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    target = Vector((w / 2, 0, -h / 2 + 0.7))
    cam.location = target + Vector((0, -20, 6))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.5
    sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(-30))
    scene.collection.objects.link(sun)
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.85, 0.82, 0.78, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.9
    scene.world = world
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_x = args.cell * cols
    scene.render.resolution_y = int(args.cell * rows * vspace / spacing)
    scene.render.filepath = str(args.out)
    bpy.ops.render.render(write_still=True)
    print(f"wrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
