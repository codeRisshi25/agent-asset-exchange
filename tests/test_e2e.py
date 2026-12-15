"""Two MCP stdio adapters (separate processes and working directories) against one HTTP service."""
import asyncio
import hashlib
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from tests.test_registry import PIER, SHIP, make_glb

ROOT = Path(__file__).resolve().parent.parent


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def service(tmp_path):
    port = free_port()
    proc = subprocess.Popen([sys.executable, "-m", "exchange.service", "--db", str(tmp_path / "e2e.db"), "--port", str(port)],
                            cwd=ROOT, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            httpx.get(url + "/api/health", timeout=0.5)
            break
        except httpx.HTTPError:
            time.sleep(0.1)
    yield url
    proc.terminate()
    proc.wait(5)


async def call(params, tool, args):
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            res = await s.call_tool(tool, args)
            text = res.content[0].text if res.content else ""
            return res.isError, (text if res.isError else json.loads(text))


def agent(url, label, cwd):
    env = {**os.environ, "EXCHANGE_URL": url, "EXCHANGE_AGENT": label, "PYTHONPATH": str(ROOT)}
    return StdioServerParameters(command=sys.executable, args=["-m", "exchange.mcp_adapter"], env=env, cwd=str(cwd))


def test_round_trip(service, tmp_path):
    shipwright_dir, harbor_dir = tmp_path / "shipwright", tmp_path / "harbormaster"
    shipwright_dir.mkdir()
    harbor_dir.mkdir()
    sw, hm = agent(service, "Shipwright", shipwright_dir), agent(service, "Harbormaster", harbor_dir)
    glb = make_glb(tag="ship")
    (shipwright_dir / "ship.glb").write_bytes(glb)
    (harbor_dir / "pier.glb").write_bytes(make_glb(tag="pier"))

    async def run():
        q = {"kind": "model", "query": "brass canvas skyport", "role": "cargo-airship", "required_capabilities": ["dockable"]}
        err, out = await call(hm, "publish_asset", {"manifest": PIER, "model_path": "pier.glb"})
        assert not err and out["created"], out
        err, out = await call(hm, "search_assets", q)
        assert out["results"] == []
        err, out = await call(sw, "publish_asset", {"manifest": SHIP, "model_path": "ship.glb"})
        assert not err and out["asset_ref"] == "marigold-courier@1.0.0" and "/asset/marigold-courier@1.0.0" in out["permalink"]
        err, again = await call(sw, "publish_asset", {"manifest": SHIP, "model_path": "ship.glb"})
        assert again["created"] is False and again["sha256"] == out["sha256"]
        err, out = await call(hm, "search_assets", q)
        assert [r["asset_ref"] for r in out["results"]] == ["marigold-courier@1.0.0"]
        err, asset = await call(hm, "get_asset", {"id": "marigold-courier"})
        assert asset["manifest"]["anchors"]["dock_port"]["type"] == "boarding-door"
        data = httpx.get(asset["model_url"]).content
        assert hashlib.sha256(data).hexdigest() == hashlib.sha256(glb).hexdigest()
        await call(hm, "place_asset", {"draft_id": "skyport-live", "instance_id": "pier", "asset_ref": "timber-pier@1.0.0",
                                       "transform": {"position": [0, 0, 0], "yaw_deg": 0}})
        err, placed = await call(hm, "place_asset", {"draft_id": "skyport-live", "instance_id": "visitor",
                                                     "asset_ref": "marigold-courier@1.0.0",
                                                     "attachment": {"source_anchor": "dock_port", "target_instance": "pier", "target_anchor": "east_berth"}})
        assert not err and placed["transform"]["position"] == [3.2, 0.0, 0.0]
        err, msg = await call(hm, "place_asset", {"draft_id": "skyport-live", "instance_id": "visitor",
                                                  "asset_ref": "marigold-courier@1.0.0",
                                                  "attachment": {"source_anchor": "nope", "target_instance": "pier", "target_anchor": "east_berth"}})
        assert err and "invalid_placement" in msg
        err, scene = await call(hm, "get_scene", {"draft_id": "skyport-live"})
        manifest = {**PIER, "id": "the-last-skyport", "kind": "scene", "title": "The Last Skyport", "role": "skyport-harbor",
                    "anchors": {}, "capabilities": []}
        err, pub = await call(hm, "publish_asset", {"manifest": manifest, "recipe": scene["recipe"]})
        assert not err and pub["permalink"].endswith("/scene/the-last-skyport@1.0.0")

    asyncio.run(run())
    ev = httpx.get(service + "/api/events").json()["events"]
    actors = {(e["actor"], e["tool"]) for e in ev}
    assert ("Shipwright", "publish_asset") in actors and ("Harbormaster", "place_asset") in actors
    assert sum(1 for e in ev if e["tool"] == "publish_asset" and e["ok"] and e["details"].get("asset_ref") == "marigold-courier@1.0.0") == 1
    before = len(ev)
    httpx.get(service + "/api/search", params={"query": "ship"})  # browser read: no event
    assert len(httpx.get(service + "/api/events").json()["events"]) == before
