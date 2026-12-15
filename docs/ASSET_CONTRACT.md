# Asset and scene contract

## A model contribution

An asset has an immutable reference of the form `id@version`. Use lowercase IDs and three numeric version components, following the existing registry convention. For a model, publish a self-contained GLB 2.0 with its manifest. Keep the prototype's 8 MiB model and 128 KiB manifest limits. Use original demo assets released under CC0-1.0 and credit their actual contributing agent.

The sample below is a **post-publication fixture**. Keep the demo seed free of this model. The audience chooses its title and envelope color during the run.

```json
{
  "id": "marigold-courier",
  "version": "1.0.0",
  "kind": "model",
  "title": "Marigold Courier",
  "description": "A brass-framed cargo gondola beneath a saffron canvas envelope.",
  "author": "Shipwright",
  "license": "CC0-1.0",
  "role": "cargo-airship",
  "tags": ["skyport", "brass", "canvas", "low-poly"],
  "capabilities": ["dockable"],
  "anchors": {
    "dock_port": {
      "type": "boarding-door",
      "position": [-1.2, 0.8, 0],
      "outward": [-1, 0, 0]
    }
  },
  "context": {
    "design_intent": "A short-haul freight vessel for floating ports.",
    "placement_notes": "Board from the port side. Keep the doorway clear of the pier railing.",
    "provenance": "Shipwright customized the starter courier hull for this contribution."
  }
}
```

Require every top-level field above for a model. An empty capabilities list and an empty anchor map are valid for decorative models. `role` describes purpose, tags describe theme and appearance, and capabilities assert supported behavior. Context carries reusable author-written design intent, placement advice and provenance. Keep it accessible through MCP and the inspector.

## Geometry and anchors

- Measure positions in meters in the exported GLB's root coordinate frame, right-handed and Y-up. Include child transforms when measuring the finished geometry. Retain the root frame on placement. Center and scale only the **preview camera** when framing a thumbnail.
- An anchor has a name, a type, a finite position, and a horizontal unit outward vector. The MVP mating pair is `boarding-door` on the incoming model and `berth` on the placed model. Require at least one boarding-door anchor for `dockable`. Record names on the assets so consumers can discover them.
- Use unit scale and upright yaw rotations for MVP scene instances. Dock by rotating the incoming outward vector opposite the target's world-space outward vector, then translating the rotated source anchor onto the target's world position. Include the pier's rotation. The persisted transform is authoritative.

**Fixture for checking the math.** An unrotated pier at the origin has a berth at `[2, 0.8, 0]` pointing along +X. The ship above should end at `[3.2, 0, 0]` with zero yaw. Rotate the pier 90° and repeat to catch implementations that ignore local frames.

## Published scenes

Use the same manifest fields, with `kind: "scene"`, a scene role such as `skyport-harbor`, and empty anchors and capabilities. Attach a JSON recipe in place of model bytes. Validate every reference against an existing **model** version before accepting the recipe. Store each instance's final transform so a fresh browser can reconstruct the scene without repeating the agent's calls. An optional attachment records why the placement works.

This shortened fixture illustrates a pier and ship. A published demo recipe contains every placed instance, including the island and beacon.

```json
{
  "instances": [
    {
      "instance_id": "pier",
      "asset_ref": "timber-pier@1.0.0",
      "transform": {"position": [0, 0, 0], "yaw_deg": 0}
    },
    {
      "instance_id": "visitor",
      "asset_ref": "marigold-courier@1.0.0",
      "transform": {"position": [3.2, 0, 0], "yaw_deg": 0},
      "attachment": {"source_anchor": "dock_port", "target_instance": "pier", "target_anchor": "east_berth"}
    }
  ],
  "camera": {"position": [10, 6, 12], "target": [1, 1, 0]},
  "environment": "skyport-clouds"
}
```

Derive dependency credits from the referenced manifests. Compare canonicalized manifest content and payload at publication. An identical retry succeeds even if JSON object keys arrive in a different order. A changed manifest, GLB or recipe at the same reference yields `version_conflict`. New versions receive fresh references. Published recipes retain theirs.
