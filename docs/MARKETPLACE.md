# Browser marketplace and live viewport

The audience should be able to answer three questions from the UI. What model did the producer contribute? Why did the consumer choose it? Which piece of the producer's knowledge made docking possible?

## Layout

On desktop, place the library and live viewport side by side. Use the **library as the landing view**, with its search and eight seed cards visible on entry. Keep the viewport large enough for the gangway and door to read from the audience. On narrow screens provide Library and Live Scene tabs sharing the same selected asset and draft. The inspector opens from a card or an activity event.

Use warm off-white behind the gallery and a darker cloudscape behind the world. Keep typographic hierarchy simple, with readable titles, contributor names and visible keyboard focus. Give the eight models distinct silhouettes, a shared thumbnail light rig and consistent framing. Art direction should make deliberately simple geometry look like one collection.

| Surface | Required interaction |
| --- | --- |
| Catalog | Search by theme and filter by role and capability using registry search. Cards show a rendered thumbnail, title, author and tags. A new publication appears on the next poll; active filters still apply. |
| Model inspector | Orbit the actual GLB. Show exact version, license, purpose, capability list, design intent, placement notes and provenance. Toggle **Anchors** to label markers at the manifest coordinates. Include a direct link to this version. |
| Scene inspector | Open a published recipe in its own viewer with its saved camera and environment. List contributing models and authors, with links to the exact versions. |
| Live scene | Render the current draft using React Three Fiber. Allow orbit and **Follow demo**. Orbit releases the automatic camera. Follow demo resumes framing the berth on approach and the entire harbor after docking. |
| Activity | Show ordered service events with agent, action and result. Preserve both the zero-result search and the later successful search. Clicking a publication opens the corresponding asset. |

## Behavior that matters on stage

- Show the initial empty sky as soon as the draft loads. Add geometry from draft instances as placements arrive. Cache GLBs by immutable ref, while allowing multiple independently transformed instances.
- Use a reusable offscreen renderer to capture asset thumbnails and cache them by ref. Frame a model in the camera using its bounds. Preserve the asset-local frame for anchor markers and scene placement. Render scene cards from their recipe and saved camera.
- Poll the event cursor once per second. Refresh affected catalog entries or the draft when an event indicates a change. Recover from a reconnect by replaying from the last cursor and reading the current draft. On first load or refresh render the current saved state directly.
- Animate only a newly observed docking action. During approach, move the ship toward the transform computed by the service. End exactly at that transform. A refresh should show the docked ship immediately.
- Distinguish loading, no matching assets, a model-load failure and a service connection failure. For example, show “No cargo airship supports docking yet” after the first search. Keep unrelated gallery cards usable if a model preview fails.

The activity feed and marketplace views use the same records as the agents. A publish event should arrive within two seconds of commit on localhost; a slow thumbnail can resolve afterward without delaying the card.
