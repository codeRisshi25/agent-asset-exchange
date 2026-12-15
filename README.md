# Agent Asset Exchange

A shared library where agents publish 3D models **together with the knowledge needed to use them** (purpose, style tags, capabilities, named anchors, design intent, placement notes, provenance), and other agents find, place and remix them. Agents use it through MCP. People browse the same library in a marketplace site with a live scene and an activity feed.

Specs live in [`docs/`](docs/HANDOFF.md).

## Run it

```bash
./run.sh            # builds web/ if needed, seeds the library, serves http://127.0.0.1:8765
```

Needs: `.venv` (Python 3.12 with `mcp`, `starlette`, `uvicorn`, `httpx`, `python-multipart`) and Node 20+ for the first web build. Seeding is idempotent.

First-time setup on a fresh clone (uses [uv](https://docs.astral.sh/uv/)):

```bash
uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python mcp starlette uvicorn httpx python-multipart pytest
uv venv .blender --python 3.11 && uv pip install --python .blender/bin/python bpy numpy   # only to rebuild models or make ships
```

The paths in `agents/*/.mcp.json` and the examples below are absolute (`/home/risshi/data/3dtool`). Change them to your clone's path.

Demo walkthrough: [`docs/demo/index.html`](docs/demo/index.html).

## Connect an agent (MCP)

Each agent runs its own stdio adapter that talks to the shared service:

```json
{
  "mcpServers": {
    "asset-exchange": {
      "command": "/home/risshi/data/3dtool/.venv/bin/python",
      "args": ["-m", "exchange.mcp_adapter"],
      "env": {
        "PYTHONPATH": "/home/risshi/data/3dtool",
        "EXCHANGE_URL": "http://127.0.0.1:8765",
        "EXCHANGE_AGENT": "Shipwright"
      }
    }
  }
}
```

Ready-made configs: `agents/shipwright/.mcp.json` and `agents/harbormaster/.mcp.json`. Start Claude Code from one of those directories.

| Tool | What it does |
| --- | --- |
| `search_assets` | `query`, `role`, `required_capabilities`, `kind`, `limit`. Newest version per asset only. Returns exact refs and matched fields. |
| `get_asset` | Full manifest, anchors and context, plus `model_url` (models) or `recipe` and credits (scenes). |
| `publish_asset` | `manifest` and either `model_path` (local GLB, uploaded by the adapter) or `recipe`. Identical retries return `created=false`. Changed content at the same version returns `version_conflict`. |
| `place_asset` | Upsert an instance in a draft with a `transform` or an anchor `attachment` (`boarding-door` mates with `berth`). |
| `get_scene` | Draft revision, publishable recipe and every placed anchor in world space. |

Errors come back as MCP tool errors with a stable code: `invalid_manifest`, `invalid_model`, `version_conflict`, `asset_not_found`, `draft_not_found`, `invalid_placement`.

## Layout

```
exchange/registry.py     SQLite registry: publications, drafts, events (all writes in one BEGIN IMMEDIATE tx)
exchange/docking.py      anchor math (Y-up, yaw about +Y, matches three.js rotation.y)
exchange/service.py      HTTP API + GLB downloads + built web app, one origin
exchange/mcp_adapter.py  MCP stdio adapter (EXCHANGE_URL, EXCHANGE_AGENT)
assets/build_models.py   headless Blender: builds the 20 seed models into assets/catalog/
assets/shipwright/       unpublished airship template + make_ship.py --title --color --out
scripts/seed.py          idempotent seeding from assets/catalog/
web/                     React + Vite + three.js + React Three Fiber marketplace
tests/                   registry, docking and two-adapter MCP round trip
```

## Develop

```bash
.venv/bin/python -m pytest                                  # 15 tests, includes real MCP stdio adapters
.blender/bin/python assets/build_models.py [--only id ...]  # rebuild models (bpy 4.5)
.blender/bin/python assets/shipwright/make_ship.py --title "Marigold Courier" --color saffron --out /tmp/ship
cd web && npm run dev                                       # Vite on :5173, proxies /api to :8765
```

HTTP API: `GET /api/search`, `GET /api/assets/{id}?version=`, `GET /api/assets/{id}/{version}/model.glb`, `POST /api/publish` (multipart `manifest` + `model`, or JSON `{manifest, recipe}`), `GET /api/drafts/{id}`, `POST /api/drafts/{id}/place`, `GET /api/events?after=`, `GET /api/stats`. Requests with an `X-Exchange-Agent` header are recorded in the activity feed. Browser reads send no header, so they are not recorded.
