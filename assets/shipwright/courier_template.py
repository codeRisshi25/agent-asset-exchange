"""Shipwright's starter courier: a cute cargo airship with a real boarding door.

Not part of the seed catalog. ``make_ship.py`` wraps this to produce a customised
GLB and manifest. Geometry (Blender Z-up, exported glTF Y-up):

* Origin: gondola horizontal centre, at the bottom of the keel (glTF y=0).
* Bow points glTF -Z; the port side, with the boarding door, faces -X.
* The anchor ``dock_port`` (type ``boarding-door``) sits at the outer edge of the
  brass door sill, on the doorway centreline, and points [-1, 0, 0].
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ASSETS))

import bpy  # noqa: E402,F401  (bpy must load before mathutils)
from mathutils import Vector  # noqa: E402

import kit  # noqa: E402
from kit import box, cyl, face, hemisphere, mat, sphere, torus  # noqa: E402

FLOOR_Z = 0.8        # door sill / cabin floor height above the keel
DOOR_W = 0.7         # doorway width (along the hull)
DOOR_H = 0.72        # doorway clear height
WALL_X = 0.6         # outer face of the side walls
WALL_T = 0.06


def _tint(hex_color: str, k: float) -> str:
    h = hex_color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    if k >= 0:
        rgb = [round(c + (255 - c) * k) for c in rgb]
    else:
        rgb = [round(c * (1 + k)) for c in rgb]
    return "#" + "".join(f"{c:02x}" for c in rgb)


def build_courier(envelope_hex: str):
    """Build the courier in the current (empty) scene. Returns ``(ob, door_anchor_gltf)``."""
    kit.reset()
    wood, dark = mat("wood"), mat("wood_dark")
    brass = mat("brass", rough=0.3, metal=0.85)
    cabin = mat("cabin", "#fff1d6", rough=0.8)
    env_main = mat("envelope", envelope_hex, rough=0.85)
    env_alt = mat("envelope_light", _tint(envelope_hex, 0.35), rough=0.85)

    # ---- hull bowl (keel at z=0, deck at FLOOR_Z)
    hx, hy = 0.72, 1.5  # hull half-width / half-length at deck level
    hemisphere((0, 0, FLOOR_Z), 1.0, wood, scale=(hx, hy, FLOOR_Z), seg=20, rings=12) \
        .rotation_euler = (math.pi, 0, 0)
    torus((0, 0, FLOOR_Z - 0.03), 1.0, 0.04, brass, scale=(hx, hy, 1), seg=28, ring=6)
    cyl((0, 0, FLOOR_Z - 0.03), 1.0, None, 0.06, dark, seg=28, scale=(hx - 0.01, hy - 0.01, 1),
        smooth=False)  # floor, top = FLOOR_Z

    # ---- cabin walls with a real doorway on the port (-X) side
    wall_h = 0.95
    zc = FLOOR_Z + wall_h / 2
    half_len = 0.75
    box((WALL_X - WALL_T / 2, 0, zc), (WALL_T, 2 * half_len, wall_h), cabin)       # starboard
    seg_len = half_len - DOOR_W / 2
    for s in (-1, 1):
        box((-WALL_X + WALL_T / 2, s * (DOOR_W / 2 + seg_len / 2), zc), (WALL_T, seg_len, wall_h),
            cabin)
    lintel_h = wall_h - DOOR_H
    box((-WALL_X + WALL_T / 2, 0, FLOOR_Z + DOOR_H + lintel_h / 2), (WALL_T, DOOR_W, lintel_h),
        cabin)
    for s in (-1, 1):  # bow / stern walls
        box((0, s * (half_len - WALL_T / 2), zc), (2 * (WALL_X - WALL_T) - 0.002, WALL_T, wall_h), cabin)
    roof_z = FLOOR_Z + wall_h
    box((0, 0, roof_z + 0.04), (2 * WALL_X + 0.14, 2 * half_len + 0.16, 0.08), dark, bevel=0.025)

    # brass door frame and sill (sill top flush with the floor)
    fx = -WALL_X - 0.015
    for s in (-1, 1):
        box((fx, s * (DOOR_W / 2 + 0.025), FLOOR_Z + DOOR_H / 2), (0.05, 0.05, DOOR_H), brass)
    box((fx, 0, FLOOR_Z + DOOR_H + 0.025), (0.05, DOOR_W + 0.1, 0.05), brass)
    sill = box((-WALL_X - 0.03, 0, FLOOR_Z - 0.015), (0.12, DOOR_W, 0.03), brass)
    # a peek inside: a parcel and a lantern
    box((0.25, 0.45, FLOOR_Z + 0.17), (0.32, 0.32, 0.34), wood, bevel=0.02)
    box((0.25, 0.45, FLOOR_Z + 0.17), (0.33, 0.06, 0.345), dark)
    sphere((0.35, -0.6, FLOOR_Z + 0.75), 0.07, mat("lamp", rough=0.2, emit=3.0), seg=10, rings=6)

    # starboard portholes
    for y in (-0.5, 0.0, 0.5):
        cyl((WALL_X + 0.005, y, FLOOR_Z + 0.5), 0.13, None, 0.03, mat("glass", rough=0.1, emit=0.3),
            rot=(0, 90, 0), seg=14)
        torus((WALL_X + 0.02, y, FLOOR_Z + 0.5), 0.13, 0.025, brass, rot=(0, 90, 0), seg=14, ring=6)

    # ---- envelope (recolourable canvas) with brass bands
    ez, ex, ey, ezr = 3.35, 1.25, 2.8, 1.15
    env = sphere((0, 0, ez), 1.0, None, scale=(ex, ey, ezr), seg=20, rings=14)
    kit.stripes(env, env_main, env_alt, count=10, axis="y")
    for y in (-1.5, 0.0, 1.5):
        f = math.sqrt(1 - (y / ey) ** 2)
        torus((0, y, ez), 1.0, 0.035, brass, rot=(90, 0, 0), scale=(ex * f + 0.012, ezr * f + 0.012, 1),
              seg=28, ring=6)
    sphere((0, ey - 0.02, ez), 0.1, brass, seg=12, rings=8)
    # tail fins at the stern (+Y in Blender is the bow, so stern is -Y)
    fin = mat("fin", _tint(envelope_hex, -0.25), rough=0.8)
    for ang in (0, 90, 180, 270):
        a = math.radians(ang)
        r = 0.78
        box((r * math.sin(a), -2.4, ez + r * math.cos(a)), (0.06, 0.8, 0.72), fin, bevel=0.02,
            rot=(0, ang, 0))
    # struts from the cabin roof to the envelope
    for sx in (-1, 1):
        for sy in (-1, 1):
            a = Vector((sx * 0.5, sy * 0.6, roof_z + 0.08))
            b = Vector((sx * 0.45, sy * 0.85, ez - ezr * 0.86))
            c = (a + b) / 2
            d = b - a
            rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_euler()
            o = cyl(c, 0.03, None, d.length, brass, seg=8)
            o.rotation_euler = rot
    # stern propeller
    py = -(half_len + 0.08)
    cyl((0, py, FLOOR_Z + 0.45), 0.06, 0.03, 0.18, brass, rot=(90, 0, 0), seg=10)
    for ang in (0, 120, 240):
        box((0, py - 0.09, FLOOR_Z + 0.45), (0.06, 0.02, 0.5), wood, bevel=0.01, rot=(0, ang, 0))
    # bow face on the envelope (it is a friendly ship)
    face((0, ey * 0.955, ez + 0.12), spacing=0.36, eye_r=0.09, forward=(0, 1, 0))

    # ---- measure the door sill before joining, then finish
    lo, hi = kit.vert_bounds(sill)
    sill_point = Vector((lo.x, (lo.y + hi.y) / 2, hi.z))
    ob, shift = kit.finish("courier", center_xy=False)
    return ob, kit.to_gltf(sill_point - shift)
