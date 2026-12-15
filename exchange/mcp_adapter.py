"""Thin MCP stdio adapter for the Agent Asset Exchange.

Each agent launches its own copy with:
  EXCHANGE_URL    shared service origin, e.g. http://127.0.0.1:8765
  EXCHANGE_AGENT  display label used for activity attribution, e.g. Shipwright

stdout carries MCP protocol messages only; diagnostics go to stderr.
"""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

logging.basicConfig(stream=sys.stderr, level=logging.WARNING)

EXCHANGE_URL = os.environ.get("EXCHANGE_URL", "http://127.0.0.1:8765").rstrip("/")
EXCHANGE_AGENT = os.environ.get("EXCHANGE_AGENT", "agent")

mcp = FastMCP(
    "asset-exchange",
    instructions=(
        "Shared library of 3D models (GLB) plus the knowledge to use them: role, tags, capabilities, "
        "named anchors and author-written context (design intent, placement notes, provenance). "
        "Search by purpose and style, read get_asset context before using a model, place models into a "
        "live scene draft (dock by anchors), and publish your own models or finished scenes. "
        "Refs are exact and immutable: id@x.y.z."
    ),
)


def _client() -> httpx.Client:
    return httpx.Client(base_url=EXCHANGE_URL, timeout=30, headers={"X-Exchange-Agent": EXCHANGE_AGENT})


def _call(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    try:
        with _client() as c:
            r = c.request(method, path, **kwargs)
    except httpx.HTTPError as exc:
        raise ToolError(f"service_unreachable: cannot reach exchange at {EXCHANGE_URL} ({exc.__class__.__name__}). Is the service running?") from None
    try:
        body = r.json()
    except ValueError:
        raise ToolError(f"service_error: HTTP {r.status_code} from {path}") from None
    if r.status_code >= 400:
        err = body.get("error", {}) if isinstance(body, dict) else {}
        parts = [f"{err.get('code', 'error')}: {err.get('message', 'request failed')}"]
        if err.get("field"):
            parts.append(f"field={err['field']}")
        if err.get("ref"):
            parts.append(f"ref={err['ref']}")
        raise ToolError(" | ".join(parts))
    return body


@mcp.tool()
def publish_asset(manifest: dict[str, Any], model_path: str | None = None,
                  recipe: dict[str, Any] | None = None) -> dict[str, Any]:
    """Publish an immutable model or scene to the shared library.

    manifest: id, version (x.y.z), kind ("model"|"scene"), title, description, author, license,
      role, tags, capabilities, anchors {name: {type, position [x,y,z] m, outward [x,0,z] unit}},
      context {design_intent, placement_notes, provenance}.
    For kind "model" pass model_path: a local self-contained .glb file (read and uploaded by this adapter).
    For kind "scene" pass recipe: usually the `recipe` returned by get_scene.
    Re-publishing identical content is safe (created=false); changed content at the same version is a
    version_conflict, so bump the version instead.
    """
    if isinstance(manifest, dict) and manifest.get("kind") == "model":
        if not model_path or recipe is not None:
            raise ToolError("invalid_manifest: a model needs model_path and no recipe | field=model_path")
        path = Path(model_path).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
        if not path.is_file():
            raise ToolError(f"invalid_model: no file at {path} | field=model_path")
        data = path.read_bytes()
        return _call("POST", "/api/publish",
                     files={"model": (path.name, data, "model/gltf-binary")},
                     data={"manifest": json.dumps(manifest)})
    if model_path is not None:
        raise ToolError("invalid_manifest: a scene takes a recipe, not model_path | field=model_path")
    return _call("POST", "/api/publish", json={"manifest": manifest, "recipe": recipe})


@mcp.tool()
def search_assets(query: str | None = None, role: str | None = None,
                  required_capabilities: list[str] | None = None, kind: str | None = None,
                  limit: int = 10) -> dict[str, Any]:
    """Find assets by purpose and style. Only the newest version of each asset is considered.

    query: free text matched against role, tags, title, description (with a few synonyms).
    role: exact role, e.g. "cargo-airship". required_capabilities: all must be present, e.g. ["dockable"].
    kind: "model" or "scene". Empty filters browse the catalog. Zero results is a normal answer.
    """
    params: dict[str, Any] = {"limit": limit}
    if query:
        params["query"] = query
    if role:
        params["role"] = role
    if kind:
        params["kind"] = kind
    if required_capabilities:
        params["capabilities"] = ",".join(required_capabilities)
    out = _call("GET", "/api/search", params=params)
    keep = ("asset_ref", "kind", "title", "author", "role", "tags", "capabilities", "anchor_names", "matched", "permalink")
    return {"results": [{k: r.get(k) for k in keep} for r in out["results"]], "total": out["total"]}


@mcp.tool()
def get_asset(id: str, version: str | None = None) -> dict[str, Any]:
    """Get one asset: exact ref, sha256, full manifest (anchors + context), and a downloadable
    model_url for models or the recipe plus dependency credits for scenes. Omit version for the newest."""
    params = {"version": version} if version else None
    return _call("GET", f"/api/assets/{id}", params=params)


@mcp.tool()
def place_asset(draft_id: str, instance_id: str, asset_ref: str, transform: dict[str, Any] | None = None,
                attachment: dict[str, Any] | None = None) -> dict[str, Any]:
    """Place (upsert) a model instance in a live scene draft. Pass exactly one of:

    transform: {"position": [x, y, z], "yaw_deg": degrees about +Y}
    attachment: {"source_anchor": anchor on this model, "target_instance": placed instance id,
                 "target_anchor": anchor on that instance} - the service computes the docked transform
                 (a "boarding-door" mates with a "berth").
    asset_ref must be exact (id@x.y.z). Identical retries keep the same revision.
    """
    body: dict[str, Any] = {"instance_id": instance_id, "asset_ref": asset_ref}
    if transform is not None:
        body["transform"] = transform
    if attachment is not None:
        body["attachment"] = attachment
    return _call("POST", f"/api/drafts/{draft_id}/place", json=body)


@mcp.tool()
def get_scene(draft_id: str) -> dict[str, Any]:
    """Read a live draft: revision, a publishable `recipe` (instances, camera, environment) and every
    placed instance's named anchors with world positions and outward directions."""
    return _call("GET", f"/api/drafts/{draft_id}")


def main() -> None:
    print(f"asset-exchange MCP adapter: agent={EXCHANGE_AGENT} url={EXCHANGE_URL} cwd={Path.cwd()}", file=sys.stderr)
    mcp.run("stdio")


if __name__ == "__main__":
    main()
