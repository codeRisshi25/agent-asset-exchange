# MVP acceptance and handoff

Use a fresh disposable demo database, two agent working directories, a reachable shared service URL, and a browser. These are acceptance criteria for the build agent. At the specification handoff only the partial registry exists.

## Gate 1 — assets, context and retrieval

- Seed twice. Expect exactly eight latest model cards and zero dockable cargo airships. The second seed creates no duplicate publications.
- Publish the model fixture from the [asset contract](ASSET_CONTRACT.md). Fetch its exact version from a separate client. Verify the GLB hash against the producer's file and the full context and anchors against the manifest.
- Submit the same payload twice with reordered manifest keys; repeat concurrently from two sessions. Expect one immutable record, one publication event, and one stable reference. Change the GLB or semantic metadata at that version and expect `version_conflict`.
- Reject an invalid GLB, a GLB with external geometry or image URIs, a dockable ship missing a boarding-door anchor, and a manifest with invalid coordinates. Failed requests must leave the catalog unchanged.
- Publish versions 1.2.0 and 1.10.0. Browsing, unversioned retrieval and discovery resolve 1.10.0. Exact retrieval of 1.2.0 still works. Filtering uses the newest manifest, even when an older version had a capability the newer one lacks.

## Gate 2 — semantic discovery and docking

- Run the canonical query from [MCP.md](MCP.md) immediately before and after publication on a fresh seed. Expect zero and then one eligible result, with matched terms. Verify the decorative balloon is discoverable by theme alone and excluded by a strict docking capability filter alone.
- Give the consumer no producer path, vessel ID or docking offset. Confirm it obtains the exact reference and boarding-door anchor through `search_assets` and `get_asset`, and the berth through `get_scene`.
- Dock the fixture ship against the unrotated pier. Expect ship position `[3.2, 0, 0]`. Repeat with the pier translated and rotated 90°. In both cases the world anchor positions must be within 1 cm and the outward vectors must oppose each other (dot product at most −0.999).
- Repeat the same placement call. Expect one visitor at the same revision. Submit a missing or incompatible anchor and an unknown model version. Expect a named error with the previous draft and revision intact.

## Gate 3 — browser and shared worlds

- Verify all eight initial cards show usable thumbnails. Open the pier inspector, toggle its anchor, and visually confirm the marker lies at the open end of the gangway. Inspect the airship after publication and confirm its marker lies at the boarding door.
- Verify the new model card and publication event show up within two seconds on localhost. Preserve the active search filters and the user's orbit camera. Browser reads must not add agent search events.
- Disconnect and reconnect the browser during placement. Expect a complete current draft and ordered events without duplicates. A full refresh after docking loads the final pose.
- Publish the harbor recipe and open its exact link in a fresh tab. Verify every instance, its transform, camera, environment and contributor credits. Publish a newer ship version and reopen the original harbor. Verify it still resolves its earlier ship version after a service restart.

## Gate 4 — final rehearsal

Run the [demo](DEMO.md) twice from fresh demo state with different names and colors. The ship must visibly reflect each audience choice. Capture the actual tool sequence, a view of the aligned gangway, and the reopened scene link. The build handoff is ready when a new operator can launch it with the documented command, run the two prompts and resume cue, and reproduce the exchange without sharing files between agents.
