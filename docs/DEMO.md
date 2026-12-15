# The Missing Airship

**Audience takeaway.** One agent contributed a model and explained how to use it. A second agent independently found it, used that knowledge to dock it, and gave the finished world back to the library.

## Prepare the world and sessions

Seed these eight original GLBs at version 1.0.0. Give them the shared skyport art direction, licenses, measured geometry and useful individual notes. Credit the contributing agents in their manifests.

| Model ID | Purpose in the library |
| --- | --- |
| `floating-island` | Grass-topped foundation for a small harbor. Include the usable top elevation in its notes. |
| `timber-pier` | Landing deck. Place the `east_berth` anchor at its open end, clear of the rail; assign type `berth`. |
| `harbor-beacon` | Warm-lit landmark. Record the base pivot so it sits on the island. |
| `sky-pine` | Evergreen for framing the island. |
| `basalt-boulder` | Rock prop with a flat ground contact. |
| `freight-crate` | Cargo prop for the pier. |
| `harbor-windsock` | Airfield detail with an elevated silhouette. |
| `decorative-balloon` | A brass-and-canvas decoration. Its role is `decoration` and its capabilities are empty. |

Prepare a separate, unpublished airship template in Shipwright's workspace with a real boarding-door opening, a recolorable envelope, and measured anchor metadata. Provide a helper accepting a title and color that writes the GLB and manifest locally. Give Harbormaster only the MCP configuration and the brief. Both sessions connect to the same registry. The scene draft is `skyport-live`.

The demo launcher should offer a fresh demo datastore containing the eight models, an empty draft, and no published scenes or eligible cargo ships. Keep the demo reset isolated from any contributor catalog. Prewarm the browser and thumbnails before presentation.

## Ready-to-use prompts

**Harbormaster — run first**

> Build a small floating harbor above the clouds in the live skyport draft. Use the asset exchange to discover the island, timber pier and beacon. Read their placement notes and arrange them with the pier's open berth facing clear sky. Use instance ID `pier` for the landing deck. Find an incoming vessel with search arguments `{"kind":"model","query":"brass canvas skyport","role":"cargo-airship","required_capabilities":["dockable"]}`. If nothing matches, leave the berth open and report that you are waiting for a contribution.

**Shipwright — run after the audience supplies the two values**

> Use your prepared courier template to make a cargo airship called **{audience name}** with a **{audience color}** canvas envelope. Export the customized GLB. Describe the design intent, provenance, and boarding clearance. Include the measured boarding-door anchor and docking capability. Publish the model and its context through the asset exchange as Shipwright. Return the published reference in your own session.

**Harbormaster — resume cue**

> Check the exchange again using your earlier vessel query. Inspect the matching model and the pier's available anchors. Dock the visitor by connecting its boarding door to the pier's berth. Read back the draft and publish it as a scene called **The Last Skyport**, crediting the source assets. Give me the link to that exact scene version.

Deliver the resume cue without copying Shipwright's output into Harbormaster. The consumer must discover the specific asset reference and anchor names through MCP.

## One-minute presentation

| Beat | What to show |
| --- | --- |
| 0–15 s | Open the gallery and empty viewport. Harbormaster places the harbor pieces. Keep the search event with zero eligible ships visible beside the decorative balloon. |
| 15–35 s | Ask for a name and a color. Shipwright customizes and publishes. Select the new card and toggle **Anchors** to show the marker at the boarding door. |
| 35–50 s | Resume Harbormaster. Show the same query returning a match, then the inbound ship aligning with the pier. Use **Follow demo** for the approach. |
| 50–60 s | Pull back. Open Harbormaster's newly published scene in a fresh tab and show Shipwright among the contributors. |

Treat the timings as a presentation target. Record actual MCP activity throughout. If the audience pauses or an agent takes longer, the viewport and feed should remain truthful to the current draft.
