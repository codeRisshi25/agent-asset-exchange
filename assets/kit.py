"""Shared low-poly modelling kit for the Agent Asset Exchange seed catalog.

Runs inside the headless Blender Python (``.blender/bin/python``, bpy 4.5).
Geometry is built in Blender's Z-up frame. Use ``to_gltf`` to convert a
Blender-space point to the exported GLB's Y-up root frame:
Blender (x, y, z) -> glTF (x, z, -y). Creatures face Blender -Y (glTF +Z).
"""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

# ---------------------------------------------------------------- palette
PALETTE = {
    "ink": "#2b2233",
    "blush": "#ff9eb5",
    "white": "#fffaf2",
    "cream": "#fff1d6",
    "butter": "#ffd84d",
    "tangerine": "#ff9a3c",
    "coral": "#ff6f61",
    "berry": "#e84a6f",
    "pink": "#ffb3c7",
    "mint": "#9be3c3",
    "leaf": "#7cc46a",
    "moss": "#4f9a58",
    "pine": "#3f7d5c",
    "sky": "#8fd3ff",
    "ocean": "#5aa9e6",
    "navy": "#3d5a99",
    "lilac": "#c3a6ff",
    "wood": "#c98b55",
    "wood_dark": "#8a5a3b",
    "stone": "#a9a3b5",
    "basalt": "#5b5f73",
    "brass": "#d9a441",
    "terracotta": "#e0855a",
    "soil": "#6b4a3a",
    "grass": "#8fd16a",
    "rock": "#b08f7a",
    "canvas": "#f4e4c1",
    "glass": "#bfe9ff",
    "lamp": "#ffcf6b",
}


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) != 6:
        raise ValueError(f"bad hex color: {hex_color}")
    return tuple(srgb_to_linear(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))


_MATS: dict[str, bpy.types.Material] = {}


def reset() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _MATS.clear()


def mat(name: str, color: str | None = None, *, rough: float = 0.75, metal: float = 0.0,
        emit: float = 0.0, alpha: float = 1.0) -> bpy.types.Material:
    """Get or create a Principled material. ``name`` may be a PALETTE key."""
    key = f"{name}|{color}|{rough}|{metal}|{emit}|{alpha}"
    if key in _MATS:
        return _MATS[key]
    hexc = color or PALETTE[name]
    rgb = hex_rgb(hexc)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if emit > 0:
        bsdf.inputs["Emission Color"].default_value = (*rgb, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "BLENDED"
    m.diffuse_color = (*rgb, alpha)
    _MATS[key] = m
    return m


# ---------------------------------------------------------------- primitives
def _obj_from_bm(bm: bmesh.types.BMesh, name: str, material, smooth: bool) -> bpy.types.Object:
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if material is not None:
        me.materials.append(material)
    return ob


def _place(ob, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    ob.location = loc
    ob.rotation_euler = [math.radians(a) for a in rot]
    ob.scale = scale if hasattr(scale, "__len__") else (scale, scale, scale)
    return ob


def sphere(loc, radius=1.0, material=None, *, scale=(1, 1, 1), rot=(0, 0, 0), seg=20, rings=12,
           smooth=True, name="sphere"):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=radius)
    return _place(_obj_from_bm(bm, name, material, smooth), loc, rot, scale)


def ico(loc, radius=1.0, material=None, *, subdiv=1, scale=(1, 1, 1), rot=(0, 0, 0), smooth=False,
        name="ico"):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=radius)
    return _place(_obj_from_bm(bm, name, material, smooth), loc, rot, scale)


def box(loc, size=(1, 1, 1), material=None, *, bevel=0.0, segs=2, rot=(0, 0, 0), name="box"):
    """Box centered at ``loc`` with full extents ``size`` (optionally rounded)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges) + list(bm.verts), offset=bevel, segments=segs,
                        affect="EDGES", profile=0.5)
    return _place(_obj_from_bm(bm, name, material, bevel > 0), loc, rot)


def cyl(loc, r1=0.5, r2=None, depth=1.0, material=None, *, seg=16, rot=(0, 0, 0), scale=(1, 1, 1),
        smooth=True, name="cyl"):
    """Cylinder/cone along local Z, centered at ``loc``. r2 is the top radius."""
    r2 = r1 if r2 is None else r2
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r1, radius2=r2,
                          depth=depth)
    ob = _obj_from_bm(bm, name, material, False)
    if smooth:  # smooth sides, flat caps
        for p in ob.data.polygons:
            p.use_smooth = abs(p.normal.z) < 0.9
    return _place(ob, loc, rot, scale)


def torus(loc, major=1.0, minor=0.1, material=None, *, seg=24, ring=8, arc=360.0, start=0.0,
          rot=(0, 0, 0), scale=(1, 1, 1), name="torus"):
    """Torus in the local XY plane. ``arc``<360 makes an open tube (smiles, handles)."""
    bm = bmesh.new()
    full = arc >= 360.0
    n_u = seg if full else max(2, int(seg * arc / 360.0)) + 1
    rows = []
    for i in range(n_u):
        a = math.radians(start + (arc * i / (seg if full else n_u - 1)))
        cx, cy = math.cos(a), math.sin(a)
        row = []
        for j in range(ring):
            b = 2 * math.pi * j / ring
            rr = major + minor * math.cos(b)
            row.append(bm.verts.new((rr * cx, rr * cy, minor * math.sin(b))))
        rows.append(row)
    n_rows = len(rows)
    for i in range(n_rows if full else n_rows - 1):
        r0, r1 = rows[i], rows[(i + 1) % n_rows]
        for j in range(ring):
            bm.faces.new((r0[j], r1[j], r1[(j + 1) % ring], r0[(j + 1) % ring]))
    if not full:
        bm.faces.new(list(reversed(rows[0])))
        bm.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _place(_obj_from_bm(bm, name, material, True), loc, rot, scale)


def wedge(loc, size=(1, 1, 1), material=None, *, rot=(0, 0, 0), name="wedge"):
    """Triangular prism: triangle in local XZ (base on -Z, apex at +Z), extruded along Y."""
    sx, sy, sz = size
    bm = bmesh.new()
    pts = [(-sx / 2, -sz / 2), (sx / 2, -sz / 2), (0, sz / 2)]
    front = [bm.verts.new((x, -sy / 2, z)) for x, z in pts]
    back = [bm.verts.new((x, sy / 2, z)) for x, z in pts]
    bm.faces.new(front)
    bm.faces.new(list(reversed(back)))
    for i in range(3):
        j = (i + 1) % 3
        bm.faces.new((front[i], back[i], back[j], front[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _place(_obj_from_bm(bm, name, material, False), loc, rot)


# ---------------------------------------------------------------- cute bits
def face(center, *, spacing=0.12, eye_r=0.03, forward=(0, -1, 0), blush=True, smile=True,
         sleepy=False, scale=1.0, eyes=True):
    """Bead eyes, blush and a smile on a surface facing ``forward`` (horizontal)."""
    f = Vector(forward).normalized()
    side = Vector((f.y, -f.x, 0)).normalized() * -1  # viewer's right -> creature's left
    c = Vector(center)
    s = scale
    ink = mat("ink", rough=0.3)
    parts = []
    rot_z = math.degrees(math.atan2(f.x, -f.y))
    for k in (-1, 1):
        p = c + side * (k * spacing * s)
        if not eyes:
            pass
        elif sleepy:
            parts.append(torus(p + Vector((0, 0, 0.01 * s)), eye_r * 1.3 * s, eye_r * 0.32 * s, ink,
                               arc=180, start=180, seg=16, ring=6, rot=(90, 0, rot_z)))
        else:
            parts.append(sphere(p, eye_r * s, ink, seg=12, rings=8, scale=(1, 0.6, 1.15),
                                rot=(0, 0, rot_z)))
            parts.append(sphere(p + Vector((0, 0, eye_r * 0.45 * s)) + side * (k * -eye_r * 0.3 * s)
                                + f * eye_r * 0.4 * s, eye_r * 0.32 * s, mat("white", rough=0.2),
                                seg=8, rings=6))
        if blush:
            parts.append(sphere(p + side * (k * eye_r * 1.6 * s) - Vector((0, 0, eye_r * 2.2 * s))
                                - f * eye_r * 0.15 * s, eye_r * 1.25 * s, mat("blush", rough=0.9),
                                seg=12, rings=8, scale=(1, 0.3, 0.6), rot=(0, 0, rot_z)))
    if smile:
        parts.append(torus(c - Vector((0, 0, eye_r * 1.6 * s)) + f * eye_r * 0.2 * s,
                           spacing * 0.38 * s, eye_r * 0.28 * s, ink, arc=140, start=200, seg=16,
                           ring=6, rot=(90, 0, rot_z)))
    return parts


# ---------------------------------------------------------------- assembly
def stripes(ob, mat_a, mat_b, count=8, axis="z"):
    """Alternate two materials by longitude around ``axis`` (balloon gores, envelopes)."""
    me = ob.data
    me.materials.clear()
    me.materials.append(mat_a)
    me.materials.append(mat_b)
    for p in me.polygons:
        c = p.center
        if axis == "z":
            ang = math.atan2(c.y, c.x)
        elif axis == "y":
            ang = math.atan2(c.z, c.x)
        else:
            ang = math.atan2(c.z, c.y)
        p.material_index = int(((ang + math.pi) / (2 * math.pi)) * count) % 2
    return ob


def hemisphere(loc, radius=1.0, material=None, *, scale=(1, 1, 1), seg=24, rings=12, name="dome"):
    """Upper half of a UV sphere (open at the bottom)."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=radius)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -1e-5], context="VERTS")
    return _place(_obj_from_bm(bm, name, material, True), loc, (0, 0, 0), scale)


def jitter(ob, amount=0.05, seed=1):
    import random
    rnd = random.Random(seed)
    me = ob.data
    for v in me.vertices:
        n = v.co.normalized() if v.co.length > 1e-6 else Vector((0, 0, 1))
        v.co += n * rnd.uniform(-amount, amount)
    return ob


def all_meshes():
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def world_bounds(objs=None):
    objs = objs or all_meshes()
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def vert_bounds(ob):
    """Exact world-space bounds of an object's vertices (Blender frame)."""
    bpy.context.view_layer.update()
    mw = ob.matrix_world
    pts = [mw @ v.co for v in ob.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def finish(name: str, *, center_xy: bool = True):
    """Bake transforms, drop the model onto z=0 (optionally centre XY), join into one mesh.

    Returns ``(object, shift)``; subtract ``shift`` from any Blender-space point measured
    before the call to express it in the finished model's frame.
    """
    objs = all_meshes()
    lo, hi = world_bounds(objs)
    shift = Vector(((lo.x + hi.x) / 2 if center_xy else 0, (lo.y + hi.y) / 2 if center_xy else 0, lo.z))
    for o in objs:
        o.data.transform(o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(Matrix.Translation(-shift))
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    ob.data.name = name
    return ob, shift


def to_gltf(p) -> list[float]:
    x, y, z = p
    return [round(x, 4), round(z, 4), round(-y + 0.0, 4)]


def export_glb(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    import contextlib
    import sys
    with contextlib.redirect_stdout(sys.stderr):  # keep stdout clean for JSON-emitting CLIs
        _export(path)


def _export(path: Path) -> None:
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_selection=False, export_apply=True,
        export_yup=True, export_cameras=False, export_lights=False, export_extras=False,
        export_texcoords=False, export_animations=False, export_skins=False,
        export_morph=False)


def model_size(ob) -> dict:
    lo, hi = vert_bounds(ob)
    return {"width_x": round(hi.x - lo.x, 3), "height_y": round(hi.z - lo.z, 3),
            "depth_z": round(hi.y - lo.y, 3)}


def validate_glb(path: Path) -> dict:
    data = Path(path).read_bytes()
    assert data[:4] == b"glTF", "magic"
    version, total = struct.unpack_from("<II", data, 4)
    assert version == 2 and total == len(data), "header"
    length, kind = struct.unpack_from("<II", data, 12)
    assert kind == 0x4E4F534A, "first chunk must be JSON"
    doc = json.loads(data[20:20 + length].rstrip(b" \x00"))
    for b in doc.get("buffers", []):
        assert "uri" not in b, "external buffer"
    for im in doc.get("images", []):
        assert "uri" not in im, "external image"
    return doc


def check_anchors(manifest: dict) -> None:
    for name, a in manifest["anchors"].items():
        assert all(math.isfinite(v) for v in a["position"]) and len(a["position"]) == 3, name
        o = a["outward"]
        assert len(o) == 3 and abs(o[1]) < 1e-9, f"{name} outward must be horizontal"
        assert abs(math.hypot(o[0], o[2]) - 1) < 1e-6, f"{name} outward must be unit"
    if "dockable" in manifest["capabilities"]:
        assert any(a["type"] == "boarding-door" for a in manifest["anchors"].values()), "dockable"


def write_manifest(path: Path, manifest: dict) -> None:
    required = ("id", "version", "kind", "title", "description", "author", "license", "role",
                "tags", "capabilities", "anchors", "context")
    missing = [k for k in required if k not in manifest]
    assert not missing, missing
    check_anchors(manifest)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
