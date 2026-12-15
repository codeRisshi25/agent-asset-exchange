import { lazy, Suspense, useState } from "react";
import { LIVE_DRAFT, useLive } from "../store";
import { CanvasGuard } from "../three/webgl";
import Activity from "./Activity";

const LiveScene = lazy(() => import("../three/LiveScene"));

/** Hero: the live draft as a wide viewport, with the agent feed laid over its right edge. */
export default function LivePanel() {
  const draft = useLive((s) => s.draft);
  const draftError = useLive((s) => s.draftError);
  const live = useLive((s) => s.livePlacements);
  const [follow, setFollow] = useState(true);
  const [failed, setFailed] = useState<string | null>(null);
  const count = draft?.recipe.instances.length ?? 0;
  return (
    <section className="hero" id="live" aria-label="Live scene">
      <div className="hero-canvas">
        {draft && (
          <CanvasGuard>
            <Suspense fallback={null}>
              <LiveScene recipe={draft.recipe} live={live} follow={follow} onUserOrbit={() => setFollow(false)} onModelError={setFailed} />
            </Suspense>
          </CanvasGuard>
        )}
      </div>
      <div className="hero-caption">
        <p className="now">
          <i aria-hidden="true" />
          Live scene
        </p>
        <h1>{LIVE_DRAFT.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())}</h1>
        <p className="state">
          {draftError
            ? draftError
            : !draft
              ? "Loading the sky"
              : count === 0
                ? "Empty sky. Waiting for an agent to place something."
                : `Revision ${draft.revision}, ${count} ${count === 1 ? "piece" : "pieces"} placed by agents. Drag to orbit.`}
        </p>
        <button className="btn" aria-pressed={follow} onClick={() => setFollow(!follow)}>
          {follow ? "Following demo" : "Follow demo"}
        </button>
        {failed && <p className="state warn">Could not load {failed}. The rest of the scene still shows.</p>}
      </div>
      <Activity />
    </section>
  );
}
