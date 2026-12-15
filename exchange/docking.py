"""Anchor math for scene placement.

Frame: meters, right-handed, Y-up (glTF). An instance transform is a position
plus a yaw rotation about +Y in degrees, matching three.js ``rotation.y``:
yaw θ maps +X to (cos θ, 0, -sin θ).
"""
from __future__ import annotations

import math
from typing import Any

MATING_PAIRS = {("boarding-door", "berth")}


def compatible(source_type: str, target_type: str) -> bool:
    return (source_type, target_type) in MATING_PAIRS


def _round(x: float) -> float:
    r = round(x, 6)
    return 0.0 if r == 0 else r


def rotate_y(v: list[float], yaw_deg: float) -> list[float]:
    t = math.radians(yaw_deg)
    c, s = math.cos(t), math.sin(t)
    x, y, z = v
    return [x * c + z * s, y, -x * s + z * c]


def heading_deg(v: list[float]) -> float:
    return math.degrees(math.atan2(-v[2], v[0]))


def normalize_yaw(yaw: float) -> float:
    y = math.fmod(yaw, 360.0)
    if y <= -180.0:
        y += 360.0
    elif y > 180.0:
        y -= 360.0
    return _round(y)


def normalize_transform(tf: Any) -> dict[str, Any]:
    from .registry import ExchangeError, _finite_vec3  # local import avoids a cycle

    if not isinstance(tf, dict) or not _finite_vec3(tf.get("position")):
        raise ExchangeError("invalid_placement", "transform.position must be [x, y, z] finite meters", field="transform.position")
    yaw = tf.get("yaw_deg", 0)
    if not isinstance(yaw, (int, float)) or isinstance(yaw, bool) or not math.isfinite(yaw):
        raise ExchangeError("invalid_placement", "transform.yaw_deg must be a finite number", field="transform.yaw_deg")
    extra = set(tf) - {"position", "yaw_deg"}
    if extra:
        raise ExchangeError("invalid_placement", f"unsupported transform fields {sorted(extra)}; MVP uses unit scale and yaw only", field="transform")
    return {"position": [_round(float(x)) for x in tf["position"]], "yaw_deg": normalize_yaw(float(yaw))}


def anchor_world(tf: dict[str, Any], anchor: dict[str, Any]) -> tuple[list[float], list[float]]:
    p = rotate_y(anchor["position"], tf["yaw_deg"])
    pos = [_round(a + b) for a, b in zip(tf["position"], p)]
    out = [_round(x) for x in rotate_y(anchor["outward"], tf["yaw_deg"])]
    return pos, out


def dock(target_tf: dict[str, Any], target_anchor: dict[str, Any], source_anchor: dict[str, Any]) -> dict[str, Any]:
    """Transform for the source model so its anchor meets the target anchor, facing it."""
    t_pos, t_out = anchor_world(target_tf, target_anchor)
    desired = [-t_out[0], 0.0, -t_out[2]]
    yaw = normalize_yaw(heading_deg(desired) - heading_deg(source_anchor["outward"]))
    s = rotate_y(source_anchor["position"], yaw)
    return {"position": [_round(a - b) for a, b in zip(t_pos, s)], "yaw_deg": yaw}
