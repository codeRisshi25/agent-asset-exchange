import copy
import json
import math
import struct
import threading

import pytest

from exchange.registry import ExchangeError, Registry


def make_glb(extra: dict | None = None, tag: str = "a") -> bytes:
    doc = {"asset": {"version": "2.0", "generator": tag}, "buffers": [{"byteLength": 4}]}
    if extra:
        doc.update(extra)
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    binc = b"\x00" * 4
    total = 12 + 8 + len(js) + 8 + len(binc)
    return (b"glTF" + struct.pack("<II", 2, total) + struct.pack("<II", len(js), 0x4E4F534A) + js
            + struct.pack("<II", len(binc), 0x004E4942) + binc)


SHIP = {
    "id": "marigold-courier", "version": "1.0.0", "kind": "model", "title": "Marigold Courier",
    "description": "A brass-framed cargo gondola beneath a saffron canvas envelope.",
    "author": "Shipwright", "license": "CC0-1.0", "role": "cargo-airship",
    "tags": ["skyport", "brass", "canvas", "low-poly"], "capabilities": ["dockable"],
    "anchors": {"dock_port": {"type": "boarding-door", "position": [-1.2, 0.8, 0], "outward": [-1, 0, 0]}},
    "context": {"design_intent": "A short-haul freight vessel.", "placement_notes": "Board from port.",
                "provenance": "test"},
}
PIER = {
    "id": "timber-pier", "version": "1.0.0", "kind": "model", "title": "Timber Pier",
    "description": "A landing deck.", "author": "Harbormaster", "license": "CC0-1.0", "role": "landing-deck",
    "tags": ["skyport", "wood"], "capabilities": [],
    "anchors": {"east_berth": {"type": "berth", "position": [2, 0.8, 0], "outward": [1, 0, 0]}},
    "context": {"design_intent": "d", "placement_notes": "p", "provenance": "test"},
}
BALLOON = {**copy.deepcopy(PIER), "id": "decorative-balloon", "title": "Decorative Balloon", "role": "decoration",
           "tags": ["brass", "canvas", "skyport"], "anchors": {}, "description": "A brass and canvas balloon."}


@pytest.fixture
def reg(tmp_path):
    r = Registry(tmp_path / "x.db")
    r.ensure_draft("skyport-live")
    yield r
    r.close()


def m(base, **kw):
    out = copy.deepcopy(base)
    out.update(kw)
    return out


def test_publish_idempotent_with_reordered_keys(reg):
    glb = make_glb()
    a = reg.publish(SHIP, model=glb, actor="Shipwright")
    reordered = dict(reversed(list(copy.deepcopy(SHIP).items())))
    b = reg.publish(reordered, model=glb, actor="Shipwright")
    assert a["created"] and not b["created"]
    assert a["asset_ref"] == b["asset_ref"] == "marigold-courier@1.0.0"
    assert a["sha256"] == b["sha256"]
    pubs = [e for e in reg.events()["events"] if e["tool"] == "publish_asset"]
    assert len(pubs) == 1


def test_concurrent_publish_one_record(tmp_path):
    db = tmp_path / "c.db"
    Registry(db).close()
    glb = make_glb()
    results, errors = [], []

    def go(label):
        r = Registry(db)
        try:
            for _ in range(5):
                results.append(r.publish(SHIP, model=glb, actor=label))
        except Exception as exc:  # pragma: no cover
            errors.append(exc)
        finally:
            r.close()

    ts = [threading.Thread(target=go, args=(f"s{i}",)) for i in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors
    assert sum(r["created"] for r in results) == 1
    r = Registry(db)
    assert len([e for e in r.events()["events"] if e["tool"] == "publish_asset"]) == 1


def test_version_conflict(reg):
    reg.publish(SHIP, model=make_glb())
    with pytest.raises(ExchangeError) as e:
        reg.publish(SHIP, model=make_glb(tag="b"))
    assert e.value.code == "version_conflict"
    with pytest.raises(ExchangeError) as e:
        reg.publish(m(SHIP, title="Other"), model=make_glb())
    assert e.value.code == "version_conflict"


@pytest.mark.parametrize("glb,code", [
    (b"not a glb at all, sorry", "invalid_model"),
    (make_glb({"buffers": [{"byteLength": 4, "uri": "x.bin"}]}), "invalid_model"),
    (make_glb({"images": [{"uri": "tex.png"}]}), "invalid_model"),
])
def test_rejects_bad_models(reg, glb, code):
    with pytest.raises(ExchangeError) as e:
        reg.publish(SHIP, model=glb)
    assert e.value.code == code
    assert reg.search(kind="model")["results"] == []


def test_rejects_bad_manifests(reg):
    with pytest.raises(ExchangeError) as e:
        reg.publish(m(SHIP, anchors={}), model=make_glb())
    assert e.value.code == "invalid_manifest" and e.value.field == "anchors"
    bad = m(SHIP)
    bad["anchors"]["dock_port"]["position"] = [0, float("nan"), 0]
    with pytest.raises(ExchangeError) as e:
        reg.publish(bad, model=make_glb())
    assert e.value.field == "anchors.dock_port.position"
    bad = m(SHIP)
    bad["anchors"]["dock_port"]["outward"] = [0, 1, 0]
    with pytest.raises(ExchangeError):
        reg.publish(bad, model=make_glb())
    assert reg.stats()["publications"] == 0


def test_numeric_version_resolution(reg):
    reg.publish(m(SHIP, version="1.2.0"), model=make_glb(tag="12"))
    reg.publish(m(SHIP, version="1.10.0", capabilities=[], anchors={}), model=make_glb(tag="110"))
    assert reg.get("marigold-courier")["asset_ref"] == "marigold-courier@1.10.0"
    assert reg.get("marigold-courier", "1.2.0")["asset_ref"] == "marigold-courier@1.2.0"
    browse = reg.search(kind="model")["results"]
    assert [r["asset_ref"] for r in browse] == ["marigold-courier@1.10.0"]
    # newest manifest drops dockable, so the strict filter finds nothing
    assert reg.search(required_capabilities=["dockable"])["results"] == []


def test_canonical_query_before_and_after(reg):
    reg.publish(PIER, model=make_glb(tag="pier"))
    reg.publish(BALLOON, model=make_glb(tag="balloon"))
    q = dict(kind="model", query="brass canvas skyport", role="cargo-airship", required_capabilities=["dockable"])
    assert reg.search(**q, actor="Harbormaster")["results"] == []
    reg.publish(SHIP, model=make_glb())
    res = reg.search(**q, actor="Harbormaster")["results"]
    assert [r["asset_ref"] for r in res] == ["marigold-courier@1.0.0"]
    assert set(res[0]["matched"]["tags"]) == {"brass", "canvas", "skyport"}
    theme = [r["id"] for r in reg.search("brass canvas")["results"]]
    assert "decorative-balloon" in theme
    assert "decorative-balloon" not in [r["id"] for r in reg.search(required_capabilities=["dockable"])["results"]]
    # synonym: harbour -> skyport
    assert reg.search("harbour")["results"]
    searches = [e for e in reg.events()["events"] if e["tool"] == "search_assets"]
    assert [e["details"]["result_count"] for e in searches] == [0, 1]


def _dist(a, b):
    return math.dist(a, b)


@pytest.mark.parametrize("pier_tf", [
    {"position": [0, 0, 0], "yaw_deg": 0},
    {"position": [5, 1, -3], "yaw_deg": 90},
    {"position": [-2, 0, 4], "yaw_deg": -135},
])
def test_docking(reg, pier_tf):
    reg.publish(PIER, model=make_glb(tag="pier"))
    reg.publish(SHIP, model=make_glb())
    reg.place("skyport-live", "pier", "timber-pier@1.0.0", transform=pier_tf)
    out = reg.place("skyport-live", "visitor", "marigold-courier@1.0.0",
                    attachment={"source_anchor": "dock_port", "target_instance": "pier", "target_anchor": "east_berth"})
    if pier_tf["yaw_deg"] == 0 and pier_tf["position"] == [0, 0, 0]:
        assert out["transform"] == {"position": [3.2, 0.0, 0.0], "yaw_deg": 0.0}
    scene = reg.get_scene("skyport-live")
    anchors = {(a["instance_id"], a["anchor"]): a for a in scene["anchors"]}
    door, berth = anchors[("visitor", "dock_port")], anchors[("pier", "east_berth")]
    assert _dist(door["world_position"], berth["world_position"]) < 0.01
    dot = sum(x * y for x, y in zip(door["world_outward"], berth["world_outward"]))
    assert dot <= -0.999


def test_placement_idempotent_and_errors_keep_draft(reg):
    reg.publish(PIER, model=make_glb(tag="pier"))
    reg.publish(SHIP, model=make_glb())
    reg.place("skyport-live", "pier", "timber-pier@1.0.0", transform={"position": [0, 0, 0], "yaw_deg": 0})
    att = {"source_anchor": "dock_port", "target_instance": "pier", "target_anchor": "east_berth"}
    a = reg.place("skyport-live", "visitor", "marigold-courier@1.0.0", attachment=att)
    b = reg.place("skyport-live", "visitor", "marigold-courier@1.0.0", attachment=att)
    assert a["revision"] == b["revision"] == 2 and not b["changed"]
    before = reg.get_scene("skyport-live")
    for kwargs, code in [
        (dict(asset_ref="marigold-courier@1.0.0", attachment={**att, "source_anchor": "nope"}), "invalid_placement"),
        (dict(asset_ref="marigold-courier@1.0.0", attachment={**att, "target_anchor": "west"}), "invalid_placement"),
        (dict(asset_ref="timber-pier@1.0.0", attachment={"source_anchor": "east_berth", "target_instance": "pier", "target_anchor": "east_berth"}), "invalid_placement"),
        (dict(asset_ref="marigold-courier@9.9.9", attachment=att), "asset_not_found"),
    ]:
        with pytest.raises(ExchangeError) as e:
            reg.place("skyport-live", "visitor2" if "timber" in kwargs["asset_ref"] else "visitor", **kwargs)
        assert e.value.code == code
    assert reg.get_scene("skyport-live") == before
    with pytest.raises(ExchangeError) as e:
        reg.get_scene("nope")
    assert e.value.code == "draft_not_found"


def test_scene_publish_and_credits(reg):
    reg.publish(PIER, model=make_glb(tag="pier"))
    reg.publish(SHIP, model=make_glb())
    reg.place("skyport-live", "pier", "timber-pier@1.0.0", transform={"position": [0, 0, 0], "yaw_deg": 0})
    reg.place("skyport-live", "visitor", "marigold-courier@1.0.0",
              attachment={"source_anchor": "dock_port", "target_instance": "pier", "target_anchor": "east_berth"})
    recipe = reg.get_scene("skyport-live")["recipe"]
    scene = {**m(PIER), "id": "the-last-skyport", "kind": "scene", "title": "The Last Skyport",
             "role": "skyport-harbor", "author": "Harbormaster", "anchors": {}, "capabilities": []}
    out = reg.publish(scene, recipe=recipe)
    assert out["created"]
    assert reg.publish(scene, recipe=json.loads(json.dumps(recipe)))["created"] is False
    got = reg.get("the-last-skyport")
    assert {c["author"] for c in got["credits"]} == {"Harbormaster", "Shipwright"}
    # newer ship version does not change the published recipe
    reg.publish(m(SHIP, version="1.1.0", title="Marigold II"), model=make_glb(tag="v2"))
    refs = [i["asset_ref"] for i in reg.get("the-last-skyport")["recipe"]["instances"]]
    assert "marigold-courier@1.0.0" in refs
    with pytest.raises(ExchangeError) as e:
        bad = copy.deepcopy(recipe)
        bad["instances"][0]["asset_ref"] = "ghost@1.0.0"
        reg.publish(m(scene, version="2.0.0"), recipe=bad)
    assert e.value.code == "asset_not_found"
