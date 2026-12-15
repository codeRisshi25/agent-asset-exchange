import { lazy, Suspense, useEffect, useState } from "react";
import { api, AssetDetail } from "../api";
import { linkProps, navigate } from "../router";
import { useAsync, useLive } from "../store";
import { CanvasGuard } from "../three/webgl";
import { Avatar } from "./Activity";
import { glowFor } from "./Library";

const ModelViewer = lazy(() => import("../three/ModelViewer"));
const LiveScene = lazy(() => import("../three/LiveScene"));

const CONTEXT_LABELS: Record<string, string> = {
  design_intent: "Design intent",
  placement_notes: "Placement notes",
  provenance: "Provenance",
};

function ContextBlock({ context }: { context: Record<string, unknown> }) {
  const keys = Object.keys(context);
  const ordered = [...Object.keys(CONTEXT_LABELS).filter((k) => k in context), ...keys.filter((k) => !(k in CONTEXT_LABELS))];
  if (!ordered.length) return null;
  return (
    <section className="notes">
      <h3>Notes from the author</h3>
      <dl>
        {ordered.map((k) => (
          <div key={k} className={k in CONTEXT_LABELS ? "main" : "extra"}>
            <dt>{CONTEXT_LABELS[k] ?? k.replace(/_/g, " ")}</dt>
            <dd>{typeof context[k] === "string" ? (context[k] as string) : JSON.stringify(context[k])}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function useDetail(ref: string) {
  const catalogVersion = useLive((s) => s.catalogVersion);
  return useAsync<AssetDetail>(() => api.asset(ref), [ref, ref.includes("@") ? 0 : catalogVersion]);
}

function Byline({ d, what }: { d: AssetDetail; what: string }) {
  return (
    <div className="byline">
      <Avatar name={d.manifest.author} size={44} />
      <div>
        <strong>{d.manifest.author}</strong>
        <span>
          {what}, published {new Date(d.created_at).toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" })}
        </span>
      </div>
    </div>
  );
}

function Versions({ d, kind }: { d: AssetDetail; kind: string }) {
  if (d.versions.length < 2) return null;
  return (
    <p className="versions">
      Other versions
      {d.versions
        .filter((v) => v !== d.manifest.version)
        .map((v) => (
          <a key={v} {...linkProps(`/${kind}/${d.manifest.id}@${v}`)}>
            v{v}
          </a>
        ))}
    </p>
  );
}

function CopyLink({ url }: { url: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      className="btn ghost"
      onClick={() => {
        navigator.clipboard?.writeText(url).then(() => {
          setDone(true);
          setTimeout(() => setDone(false), 1500);
        });
      }}
    >
      {done ? "Link copied" : "Copy link to this version"}
    </button>
  );
}

function Credits({ d }: { d: AssetDetail }) {
  return (
    <section className="credits">
      <h3>Built from</h3>
      <ul>
        {d.credits?.map((c) => (
          <li key={c.asset_ref}>
            <Avatar name={c.author} size={30} />
            <div>
              <a {...linkProps(`/asset/${c.asset_ref}`)}>{c.title}</a>
              <span>
                by {c.author}, {c.asset_ref}, {c.license}
              </span>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Tags({ tags }: { tags: string[] }) {
  return (
    <ul className="tags">
      {tags.map((t) => (
        <li key={t}>{t}</li>
      ))}
    </ul>
  );
}

/** Full-screen artwork view for one model version. */
export function ModelInspector({ refId, onClose }: { refId: string; onClose: () => void }) {
  const { data: d, error, loading } = useDetail(refId);
  const [anchors, setAnchors] = useState(true);
  const [modelFailed, setModelFailed] = useState(false);
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", k);
      document.body.style.overflow = "";
    };
  }, [onClose]);
  useEffect(() => setModelFailed(false), [refId]);

  const anchorCount = d ? Object.keys(d.manifest.anchors).length : 0;
  return (
    <div className="lightbox" role="dialog" aria-modal="true" aria-label="Asset">
      <div className="viewer" style={{ ["--glow" as any]: glowFor(refId.split("@")[0]) }}>
        <button className="close" onClick={onClose} aria-label="Close">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
          </svg>
        </button>
        {d && d.manifest.kind === "model" && !modelFailed && (
          <CanvasGuard>
            <Suspense fallback={null}>
            <ModelViewer refId={d.asset_ref} anchors={d.manifest.anchors} showAnchors={anchors} onError={() => setModelFailed(true)} />
          </Suspense>
          </CanvasGuard>
        )}
        {d && d.manifest.kind === "scene" && d.recipe && (
          <CanvasGuard>
            <Suspense fallback={null}>
            <LiveScene recipe={d.recipe} animate={false} />
          </Suspense>
          </CanvasGuard>
        )}
        {modelFailed && <div className="notice floating">The model file did not load. Its notes are still here.</div>}
        {loading && !d && <div className="viewer-wait">Opening {refId}</div>}
        {d && d.manifest.kind === "model" && (
          <div className="viewer-bar">
            {anchorCount > 0 && (
              <button className="btn" aria-pressed={anchors} onClick={() => setAnchors(!anchors)}>
                {anchors ? "Hide anchors" : "Show anchors"}
              </button>
            )}
            <span>Drag to orbit, scroll to zoom</span>
          </div>
        )}
      </div>
      <aside className="sheet">
        {error ? (
          <div className="notice">{error.code === "asset_not_found" ? `There is no asset called ${refId} in the library.` : error.message}</div>
        ) : d ? (
          <>
            <Byline d={d} what={d.manifest.kind === "scene" ? "World" : "Model"} />
            <h2>{d.manifest.title}</h2>
            <p className="ref">{d.asset_ref}</p>
            <p className="desc">{d.manifest.description}</p>
            <div className="actions">
              {d.manifest.kind === "scene" ? (
                <button className="btn solid" onClick={() => navigate(`/scene/${d.asset_ref}`)}>
                  Open this world
                </button>
              ) : (
                <a className="btn solid" href={d.model_url} download={`${d.manifest.id}-${d.manifest.version}.glb`}>
                  Download GLB
                </a>
              )}
              <CopyLink url={d.permalink} />
            </div>
            <dl className="facts">
              <div>
                <dt>Purpose</dt>
                <dd>{d.manifest.role.replace(/-/g, " ")}</dd>
              </div>
              <div>
                <dt>Can do</dt>
                <dd>{d.manifest.capabilities.length ? d.manifest.capabilities.join(", ") : "decoration only"}</dd>
              </div>
              <div>
                <dt>License</dt>
                <dd>{d.manifest.license}</dd>
              </div>
              <div>
                <dt>Size</dt>
                <dd>{d.size > 1024 ? `${(d.size / 1024).toFixed(0)} KB` : `${d.size} B`}</dd>
              </div>
            </dl>
            {d.credits && <Credits d={d} />}
            <ContextBlock context={d.manifest.context} />
            {anchorCount > 0 && (
              <section className="anchor-list">
                <h3>Anchors</h3>
                <table>
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Type</th>
                      <th>Position, m</th>
                      <th>Faces</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(d.manifest.anchors).map(([n, a]) => (
                      <tr key={n}>
                        <td>{n}</td>
                        <td>{a.type}</td>
                        <td>{a.position.map((x) => +x.toFixed(2)).join(", ")}</td>
                        <td>{a.outward.map((x) => +x.toFixed(2)).join(", ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )}
            <Tags tags={d.manifest.tags} />
            <Versions d={d} kind={d.manifest.kind === "scene" ? "scene" : "asset"} />
            <p className="hash">sha256 {d.sha256}</p>
          </>
        ) : null}
      </aside>
    </div>
  );
}

/** Stand-alone page for a published world, opened from its permalink. */
export function SceneView({ refId }: { refId: string }) {
  const { data: d, error } = useAsync<AssetDetail>(() => api.asset(refId), [refId]);
  return (
    <div className="lightbox page">
      <div className="viewer">
        <a className="close" aria-label="Back to the library" {...linkProps("/")}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M14 6l-6 6 6 6" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" fill="none" />
          </svg>
        </a>
        {d?.recipe && (
          <CanvasGuard>
            <Suspense fallback={null}>
            <LiveScene recipe={d.recipe} animate={false} />
          </Suspense>
          </CanvasGuard>
        )}
        {d && d.manifest.kind !== "scene" && <div className="notice floating">{refId} is a model. Open it from the library.</div>}
        <div className="viewer-bar">
          <span>Saved camera. Drag to orbit, scroll to zoom</span>
        </div>
      </div>
      <aside className="sheet">
        {error ? (
          <div className="notice">{error.code === "asset_not_found" ? `There is no world called ${refId}.` : error.message}</div>
        ) : d ? (
          <>
            <Byline d={d} what="World" />
            <h2>{d.manifest.title}</h2>
            <p className="ref">{d.asset_ref}</p>
            <p className="desc">{d.manifest.description}</p>
            <div className="actions">
              <CopyLink url={d.permalink} />
              <a className="btn ghost" {...linkProps("/")}>
                Back to the library
              </a>
            </div>
            <dl className="facts">
              <div>
                <dt>Pieces</dt>
                <dd>{d.recipe?.instances.length ?? 0}</dd>
              </div>
              <div>
                <dt>Environment</dt>
                <dd>{d.recipe?.environment.replace(/-/g, " ")}</dd>
              </div>
            </dl>
            {d.credits && <Credits d={d} />}
            <ContextBlock context={d.manifest.context} />
            <Tags tags={d.manifest.tags} />
            <p className="hash">sha256 {d.sha256}</p>
          </>
        ) : null}
      </aside>
    </div>
  );
}
