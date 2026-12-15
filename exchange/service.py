"""HTTP service for the Agent Asset Exchange.

One origin serves the JSON API, immutable GLB downloads and the built browser
marketplace. MCP adapters identify their agent with the ``X-Exchange-Agent``
header; only those requests are written to the activity feed, so browser
reads never appear as agent actions.

Run: python -m exchange.service --db data/exchange.db --port 8765
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import uvicorn
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .registry import ExchangeError, Registry

ROOT = Path(__file__).resolve().parent.parent
WEB_DIST = ROOT / "web" / "dist"
STATUS = {
    "invalid_manifest": 400, "invalid_model": 400, "invalid_placement": 400,
    "version_conflict": 409, "asset_not_found": 404, "draft_not_found": 404,
}


def _actor(request: Request) -> str | None:
    label = request.headers.get("x-exchange-agent", "").strip()
    return label[:64] or None


def _origin(request: Request) -> str:
    configured = os.environ.get("EXCHANGE_PUBLIC_URL")
    return (configured or str(request.base_url)).rstrip("/")


def _error(exc: ExchangeError) -> JSONResponse:
    return JSONResponse({"error": exc.to_dict()}, status_code=STATUS.get(exc.code, 400))


def _decorate(request: Request, item: dict[str, Any]) -> dict[str, Any]:
    origin = _origin(request)
    ref = item["asset_ref"]
    aid, ver = ref.split("@")
    kind = item.get("kind") or item.get("manifest", {}).get("kind")
    item["permalink"] = f"{origin}/{'scene' if kind == 'scene' else 'asset'}/{ref}"
    if kind == "model":
        item["model_url"] = f"{origin}/api/assets/{aid}/{ver}/model.glb"
    return item


def build_app(registry: Registry) -> Starlette:
    async def health(request: Request) -> Response:
        return JSONResponse({"ok": True})

    async def stats(request: Request) -> Response:
        return JSONResponse(registry.stats())

    async def search(request: Request) -> Response:
        q = request.query_params
        caps = [c.strip() for c in q.get("capabilities", "").split(",") if c.strip()]
        try:
            out = registry.search(q.get("query") or None, role=q.get("role") or None, required_capabilities=caps,
                                  kind=q.get("kind") or None, limit=int(q.get("limit") or 10), actor=_actor(request))
        except ExchangeError as exc:
            return _error(exc)
        out["results"] = [_decorate(request, r) for r in out["results"]]
        return JSONResponse(out)

    async def get_asset(request: Request) -> Response:
        try:
            out = registry.get(request.path_params["asset_id"], request.query_params.get("version") or None,
                               actor=_actor(request))
        except ExchangeError as exc:
            return _error(exc)
        return JSONResponse(_decorate(request, out))

    async def model_glb(request: Request) -> Response:
        try:
            data, digest = registry.model_bytes(request.path_params["asset_id"], request.path_params["version"])
        except ExchangeError as exc:
            return _error(exc)
        return Response(data, media_type="model/gltf-binary", headers={
            "Cache-Control": "public, max-age=31536000, immutable", "ETag": f'"{digest}"',
            "X-Content-SHA256": digest})

    async def publish(request: Request) -> Response:
        ctype = request.headers.get("content-type", "")
        model = recipe = None
        try:
            if ctype.startswith("multipart/form-data"):
                form = await request.form(max_part_size=9 * 1024 * 1024)
                raw = form.get("manifest")
                if raw is None:
                    raise ExchangeError("invalid_manifest", "multipart upload needs a 'manifest' field", field="manifest")
                if not isinstance(raw, str):
                    raw = (await raw.read()).decode()
                manifest = json.loads(raw)
                upload = form.get("model")
                if upload is not None:
                    model = await upload.read() if not isinstance(upload, str) else upload.encode()
                if form.get("recipe") is not None:
                    recipe = json.loads(form["recipe"])
            else:
                body = await request.json()
                if not isinstance(body, dict):
                    raise ExchangeError("invalid_manifest", "body must be an object with manifest and recipe", field="manifest")
                manifest, recipe = body.get("manifest"), body.get("recipe")
            out = registry.publish(manifest, model=model, recipe=recipe, actor=_actor(request))
        except json.JSONDecodeError:
            return _error(ExchangeError("invalid_manifest", "manifest or recipe is not valid JSON", field="manifest"))
        except ExchangeError as exc:
            if _actor(request):
                registry.record_event(_actor(request), "publish_asset", {"error": exc.to_dict()}, ok=False)
            return _error(exc)
        return JSONResponse(_decorate(request, out), status_code=201 if out["created"] else 200)

    async def get_draft(request: Request) -> Response:
        try:
            return JSONResponse(registry.get_scene(request.path_params["draft_id"], actor=_actor(request)))
        except ExchangeError as exc:
            return _error(exc)

    async def place(request: Request) -> Response:
        try:
            body = await request.json()
        except json.JSONDecodeError:
            return _error(ExchangeError("invalid_placement", "body must be JSON", field="body"))
        if not isinstance(body, dict):
            return _error(ExchangeError("invalid_placement", "body must be an object", field="body"))
        try:
            out = registry.place(request.path_params["draft_id"], body.get("instance_id"), body.get("asset_ref"),
                                 transform=body.get("transform"), attachment=body.get("attachment"),
                                 actor=_actor(request))
        except ExchangeError as exc:
            if _actor(request):
                registry.record_event(_actor(request), "place_asset", {
                    "draft_id": request.path_params["draft_id"], "instance_id": body.get("instance_id"),
                    "asset_ref": body.get("asset_ref"), "error": exc.to_dict()}, ok=False)
            return _error(exc)
        return JSONResponse(out)

    async def events(request: Request) -> Response:
        try:
            after = int(request.query_params.get("after", "0"))
        except ValueError:
            after = 0
        return JSONResponse(registry.events(after))

    async def spa(request: Request) -> Response:
        index = WEB_DIST / "index.html"
        if not index.exists():
            return JSONResponse({"error": {"code": "frontend_not_built", "message": "run: cd web && npm run build"}}, status_code=503)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    async def not_found(request: Request, exc: HTTPException) -> Response:
        if request.url.path.startswith("/api/"):
            return JSONResponse({"error": {"code": "not_found", "message": "unknown endpoint"}}, status_code=exc.status_code)
        return await spa(request)

    routes = [
        Route("/api/health", health),
        Route("/api/stats", stats),
        Route("/api/search", search),
        Route("/api/assets/{asset_id}", get_asset),
        Route("/api/assets/{asset_id}/{version}/model.glb", model_glb),
        Route("/api/publish", publish, methods=["POST"]),
        Route("/api/drafts/{draft_id}", get_draft),
        Route("/api/drafts/{draft_id}/place", place, methods=["POST"]),
        Route("/api/events", events),
    ]
    if (WEB_DIST / "assets").exists():
        routes.append(Mount("/assets", StaticFiles(directory=WEB_DIST / "assets")))
    routes.append(Route("/{path:path}", spa))
    return Starlette(routes=routes, exception_handlers={404: not_found},
                     middleware=[Middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])])


def main() -> None:
    p = argparse.ArgumentParser(description="Agent Asset Exchange HTTP service")
    p.add_argument("--db", default=os.environ.get("EXCHANGE_DB", str(ROOT / "data" / "exchange.db")))
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--draft", default="skyport-live", help="draft to create at revision 0 if missing")
    args = p.parse_args()
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    registry = Registry(args.db)
    registry.ensure_draft(args.draft)
    print(f"exchange: db={args.db} url=http://{args.host}:{args.port}", file=sys.stderr)
    uvicorn.run(build_app(registry), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
