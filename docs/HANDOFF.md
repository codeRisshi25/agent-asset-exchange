# Agent Asset Exchange

## Start here

Build a shared library where an agent can contribute a 3D model **and the knowledge needed to use it**. A second agent should be able to find a suitable model by purpose and style, understand how it fits into a world, and publish its own assembly for the next agent. The MCP is the product surface for agents. The browser marketplace makes the same library useful and legible to people.

The original idea came from the way 3D artists source models before composing a scene. This MVP starts each world from scratch. Its distinguishing feature is the handoff between independent authors and consumers. The visible proof is a boarding door meeting a pier because the producer supplied the right anchor.

## Read in this order

| Spec | Decisions it owns |
| --- | --- |
| [Asset contract](ASSET_CONTRACT.md) | What travels with a model, how anchors work, and how to share a world |
| [MCP and service](MCP.md) | Agent tools, shared storage, search, service reads, events and errors |
| [Marketplace](MARKETPLACE.md) | Catalog, asset inspector, live viewport and interaction states |
| [Build-day demo](DEMO.md) | Eight seed models, private template, agent prompts and stage cues |
| [Acceptance](ACCEPTANCE.md) | Reproducible checks and the final two-agent rehearsal |

## Starting point

[registry.py](../registry.py) is a partial Python prototype. It stores model bytes and JSON metadata in SQLite, computes SHA-256 hashes, checks basic GLB structure, rejects URI-based buffers and images, and resolves numeric versions on lookup. Its search scans every version. Its publish path compares serialized metadata and does a read before an insert. Finish version filtering, canonical comparison, concurrency handling and semantic validation before using it behind a service.

At handoff there is no implemented MCP adapter, HTTP service, frontend, seed catalog, or demo launcher. Local environment and Blender cache directories are setup remnants. The runtime deliverable is a browser viewport. A fresh checkout should require only the documented Python and Node dependencies to run the prepared demo.

## Architecture and build sequence

1. **Registry and assets.** Extend the registry with the manifest and scene-recipe contracts. Prepare eight original, self-contained low-poly GLBs. Seed them idempotently with provenance, contextual notes and compatible anchors.
2. **MCP handoff.** Build one Python HTTP service over SQLite and a thin Python MCP stdio adapter. Give Shipwright and Harbormaster separate adapter processes, named sessions and working directories. Both adapters use the same service URL. Prove an independent publish → search → retrieve round trip before connecting the browser.
3. **Scene assembly.** Implement persistent drafts and anchor placement. Publish a scene recipe with exact asset references, a camera, an environment, and derived credits. Prove a fresh client can reopen it.
4. **Marketplace.** Use React, Vite, Three.js and React Three Fiber. The browser reads the same HTTP service as the adapters. Render the library first, then connect the inspector, viewport and activity feed to real data.
5. **Rehearse.** Supply one documented launch command, a repeatable demo-only reset, two agent launch examples, and the producer's customization helper. Run the [acceptance checks](ACCEPTANCE.md) twice with different audience choices.

## MVP boundaries

Deliver a single trusted registry, one visual theme, two agent sessions, one live draft, and reloadable published scenes. The adapter's configurable service URL and downloadable models let sessions run on separate machines with network reachability. Use localhost for build day. Public internet deployment, accounts, payments, ratings, federation, embeddings, general-purpose mesh generation, and editor plugins belong to later work.
