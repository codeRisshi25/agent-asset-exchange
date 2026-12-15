# Producer and consumer MCP

## How the pieces connect

Each agent launches its own stdio adapter with a service URL, an agent label, and its own working directory. Use `EXCHANGE_URL` and `EXCHANGE_AGENT` as the configuration names. Both adapters talk to one HTTP service backed by SQLite. Serve the browser app and model downloads from that origin. The adapters use the official MCP SDK. Keep stdio available for protocol messages and write diagnostics to stderr.

An adapter reads the producer's local GLB and uploads it to the service. A consumer receives versioned URLs and structured metadata. A local file path must never be needed on the other agent's machine. Use the configured label for event attribution. Labels are display identities for the trusted demo.

## Tool surface

| Tool | Arguments | Successful result |
| --- | --- | --- |
| `publish_asset` | `manifest` and exactly one of `model_path` or `recipe`, matching the manifest kind | `asset_ref`, `sha256`, `permalink`, `created`. The permalink opens this version in the marketplace. A repeat returns the same ref and hash with `created=false`. |
| `search_assets` | Optional `query`, `role`, `required_capabilities`, `kind`, `limit` (default 10, max 100) | `results` with exact ref, title, author, role, tags, capabilities and matched terms. Empty filters browse the catalog. An empty result is a successful search. |
| `get_asset` | `id`, optional `version` | Resolved ref, hash, full manifest, and either a versioned downloadable `model_url` or a `recipe` with dependency credits. |
| `place_asset` | `draft_id`, `instance_id`, exact `asset_ref`, and exactly one of `transform` or `attachment` | Resolved transform, instance ID, draft revision. Upsert by instance ID. Identical retries preserve the revision. |
| `get_scene` | `draft_id` | Draft revision, publishable `recipe`, and named anchors for placed instances with types and world positions/directions. |

The launcher creates the empty `skyport-live` draft at revision 0 with the demo camera and environment. Return `draft_not_found` for an unknown draft. The consumer publishes a world by passing the recipe from `get_scene` to `publish_asset` with a scene manifest.

**Canonical discovery query used before and after publication**

```json
{"kind":"model","query":"brass canvas skyport","role":"cargo-airship","required_capabilities":["dockable"]}
```

**Docking call after discovery** (example values from the fixture)

```json
{
  "draft_id": "skyport-live",
  "instance_id": "visitor",
  "asset_ref": "marigold-courier@1.0.0",
  "attachment": {"source_anchor":"dock_port","target_instance":"pier","target_anchor":"east_berth"}
}
```

Use the actual resolved ref and anchor names returned during a run. See the [asset contract](ASSET_CONTRACT.md) for coordinates and the placement example.

## Search and persistence

Select the highest numeric version per ID before filtering. Apply exact kind, role and **all** required capabilities. Apply text ranking to the survivors. Start with case-insensitive matching of role, tags, title and description, weighted in that order, with a small documented synonym list (for example, harbor/harbour/skyport). For nonempty text require a matching term. Break ties by ID. Return which fields matched. Context stays available in full on retrieval.

Store publications with a unique ID/version pair. Make idempotency and event emission transactional, including concurrent submissions. Persist drafts separately from immutable publications. Resolve the exact model, validate compatible anchors, and update an instance and its draft revision in one transaction. A failed placement leaves the draft and its revision intact.

## HTTP and events

- Expose shared service operations for publish, search, retrieve, draft reads and placement. Accept model uploads as bytes plus a JSON manifest. Hash GLB bytes for models and canonical recipe JSON for scenes. Compare the manifest separately for idempotency.
- The browser needs catalog list/search, exact manifest, exact GLB download, published recipe, live draft, and `events?after=<cursor>` reads. Generate model URLs using the configured reachable service origin. Use exact refs in asset permalinks. Keep the browser a reader of agent actions during the demo.
- Give each activity event a monotonic cursor, time, actor, tool and relevant details (search filters and result count, asset ref, or draft/instance/revision). Record real MCP calls. Browser polling and browser-side searches should not appear as agent actions. A retried publish must not create a second publication event.
- Report stable error codes with a short actionable message. Cover `invalid_manifest`, `invalid_model`, `version_conflict`, `asset_not_found`, `draft_not_found`, and `invalid_placement`. Include the offending field or ref. Return these as MCP tool errors so agents can correct their arguments.
