"""Shipwright's customisation helper: title + envelope colour -> GLB + manifest.

    .blender/bin/python assets/shipwright/make_ship.py --title "Marigold Courier" \\
        --color saffron --out /path/to/shipwright-workspace/out

``--color`` accepts #rrggbb, #rgb or a common colour name. Writes ``<id>.glb`` and
``<id>.json`` into ``--out`` and prints a JSON summary (paths, id, sha256, anchor)
to stdout. The manifest's anchor is measured from the exported geometry.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import courier_template as ct  # noqa: E402
import kit  # noqa: E402

COLORS = {
    "red": "#e5484d", "crimson": "#d6304a", "scarlet": "#ff3b30", "orange": "#ff8a2b",
    "tangerine": "#ff9a3c", "saffron": "#f4b400", "marigold": "#f2a900", "gold": "#e6b422",
    "amber": "#ffbf00", "yellow": "#ffd84d", "lemon": "#fff44f", "lime": "#a3e635",
    "green": "#4caf50", "mint": "#7ee0b5", "emerald": "#2ecc71", "teal": "#14b8a6",
    "turquoise": "#40e0d0", "cyan": "#22d3ee", "sky": "#7cc8ff", "blue": "#3b82f6",
    "navy": "#1e3a8a", "indigo": "#6366f1", "violet": "#8b5cf6", "purple": "#a855f7",
    "lavender": "#c4b5fd", "lilac": "#c8a2c8", "magenta": "#d946ef", "pink": "#ff8fb1",
    "rose": "#f43f5e", "coral": "#ff6f61", "peach": "#ffb38a", "brown": "#8b5a2b",
    "chocolate": "#7b3f00", "white": "#f8f8f2", "cream": "#fff1d6", "silver": "#c0c0c8",
    "grey": "#9ca3af", "gray": "#9ca3af", "black": "#2b2b33", "charcoal": "#36454f",
}


def resolve_color(value: str) -> tuple[str, str]:
    """Return (hex, display name)."""
    v = value.strip()
    if re.fullmatch(r"#?[0-9a-fA-F]{6}|#?[0-9a-fA-F]{3}", v):
        h = v.lstrip("#").lower()
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return "#" + h, "#" + h
    key = v.lower().replace(" ", "").replace("-", "")
    if key in COLORS:
        return COLORS[key], v.lower()
    raise SystemExit(f"unknown colour {value!r}: use #rrggbb or one of {', '.join(sorted(COLORS))}")


def slugify(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    s = re.sub(r"-{2,}", "-", s)[:100]
    if not s or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,100}", s):
        raise SystemExit(f"title {title!r} does not produce a valid id")
    return s


def make_ship(title: str, color: str, out: Path, version: str = "1.0.0",
              author: str = "Shipwright", asset_id: str | None = None) -> dict:
    hex_color, color_name = resolve_color(color)
    aid = asset_id or slugify(title)
    ob, door = ct.build_courier(hex_color)
    dims = kit.model_size(ob)
    door = [round(v, 3) for v in door]
    manifest = {
        "id": aid,
        "version": version,
        "kind": "model",
        "title": title.strip(),
        "description": f"A brass-framed cargo gondola beneath a {color_name} canvas envelope.",
        "author": author,
        "license": "CC0-1.0",
        "role": "cargo-airship",
        "tags": ["skyport", "brass", "canvas", "low-poly", "airship", "cargo"]
        + ([color_name] if color_name.isalpha() else []),
        "capabilities": ["dockable"],
        "anchors": {
            "dock_port": {"type": "boarding-door", "position": door, "outward": [-1, 0, 0]},
        },
        "context": {
            "design_intent": "A short-haul freight vessel for floating ports: a round, friendly "
                             "canvas envelope over a brass-trimmed cargo gondola.",
            "placement_notes": (
                f"Board from the port side (-X). The doorway is {ct.DOOR_W} m wide and "
                f"{ct.DOOR_H} m tall; its brass sill is {ct.FLOOR_Z} m above the keel and the "
                f"dock_port anchor marks the sill's outer edge at {door}. Dock by meeting a berth "
                "anchor with the door facing it; keep the doorway clear of the pier railing. The "
                f"envelope overhangs the gondola (about {dims['width_x']} m wide) from "
                "2.2 m up, so leave headroom above the berth."),
            "provenance": f"{author} customized the starter courier hull "
                          f"(assets/shipwright/courier_template.py) for this contribution: "
                          f"title '{title.strip()}', envelope {hex_color}. Built with headless "
                          "Blender bpy 4.5.",
            "boarding_clearance_m": {"door_width": ct.DOOR_W, "door_height": ct.DOOR_H,
                                     "sill_height": ct.FLOOR_Z},
            "dimensions_m": dims,
            "envelope_color": hex_color,
        },
    }
    out.mkdir(parents=True, exist_ok=True)
    glb = out / f"{aid}.glb"
    kit.export_glb(glb)
    kit.validate_glb(glb)
    kit.write_manifest(out / f"{aid}.json", manifest)
    return {"id": aid, "ref": f"{aid}@{version}", "glb": str(glb), "manifest": str(out / f"{aid}.json"),
            "sha256": hashlib.sha256(glb.read_bytes()).hexdigest(), "size": glb.stat().st_size,
            "anchor": manifest["anchors"]["dock_port"], "envelope_color": hex_color}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Customise Shipwright's courier airship.")
    ap.add_argument("--title", required=True)
    ap.add_argument("--color", required=True, help="#rrggbb or a colour name")
    ap.add_argument("--out", type=Path, default=Path.cwd() / "out")
    ap.add_argument("--version", default="1.0.0")
    ap.add_argument("--author", default="Shipwright")
    ap.add_argument("--id", dest="asset_id", default=None, help="override the id slug")
    args = ap.parse_args(argv)
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", args.version):
        raise SystemExit("--version must be x.y.z")
    print(json.dumps(make_ship(args.title, args.color, args.out.resolve(), args.version,
                               args.author, args.asset_id), indent=2))


if __name__ == "__main__":
    main()
