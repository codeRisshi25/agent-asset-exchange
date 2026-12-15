import { useEffect, useMemo, useState } from "react";
import { api, SearchResult } from "../api";
import { linkProps } from "../router";
import { useLive } from "../store";
import { modelThumbnail, sceneThumbnail } from "../three/thumbs";
import { hasWebGL, NO_WEBGL_HELP } from "../three/webgl";
import { Avatar } from "./Activity";

const GLOWS = ["#ff9d6e", "#6eb6ff", "#ffcf5c", "#7fe0a0", "#d79bff", "#5fe0d2", "#ff8fb5"];

export function glowFor(id: string) {
  let h = 0;
  for (const c of id) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return GLOWS[h % GLOWS.length];
}

function Thumb({ item }: { item: SearchResult }) {
  const [src, setSrc] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    setFailed(false);
    const p =
      item.kind === "model"
        ? modelThumbnail(item.asset_ref)
        : api.asset(item.asset_ref).then((d) => sceneThumbnail(item.asset_ref, d.recipe!));
    p.then(
      (s) => alive && setSrc(s),
      () => alive && setFailed(true),
    );
    return () => {
      alive = false;
    };
  }, [item.asset_ref, item.kind]);
  if (failed)
    return <div className="thumb-fail">{hasWebGL() ? "Preview unavailable. The model file did not load." : "No preview: 3D graphics are off in this browser."}</div>;
  if (!src) return <div className="thumb-wait" aria-label="Rendering preview" />;
  return <img src={src} alt={`${item.title} preview`} draggable={false} />;
}

function Tile({ item, fresh }: { item: SearchResult; fresh: boolean }) {
  const path = `/${item.kind === "scene" ? "scene" : "asset"}/${item.asset_ref}`;
  const big = item.kind === "scene" || item.capabilities.includes("dockable");
  return (
    <a
      className={`tile${big ? " big" : ""}${fresh ? " fresh" : ""}${item.kind === "scene" ? " world" : ""}`}
      style={{ ["--glow" as any]: glowFor(item.id) }}
      {...linkProps(path)}
    >
      <div className="tile-art">
        <Thumb item={item} />
      </div>
      <div className="tile-flags">
        {fresh && <span className="flag new">New</span>}
        {item.kind === "scene" && <span className="flag">World</span>}
        {item.capabilities.includes("dockable") && <span className="flag">Docks at a berth</span>}
        {item.anchor_names.length > 0 && item.kind === "model" && (
          <span className="flag ghost">
            {item.anchor_names.length} {item.anchor_names.length === 1 ? "anchor" : "anchors"}
          </span>
        )}
      </div>
      <div className="tile-info">
        <h3>{item.title}</h3>
        <p>
          <Avatar name={item.author} size={20} />
          {item.author}
          <span className="role">{item.role.replace(/-/g, " ")}</span>
        </p>
        <ul className="tags">
          {item.tags.slice(0, 4).map((t) => (
            <li key={t} className={item.matched?.tags?.some((m) => t.includes(m)) ? "hit" : ""}>
              {t}
            </li>
          ))}
        </ul>
      </div>
    </a>
  );
}

export interface Filters {
  query: string;
  role: string;
  dockable: boolean;
  kind: "" | "model" | "scene";
}

export const NO_FILTERS: Filters = { query: "", role: "", dockable: false, kind: "" };

export default function Library({ filters, setFilters }: { filters: Filters; setFilters: (f: Filters) => void }) {
  const catalogVersion = useLive((s) => s.catalogVersion);
  const conn = useLive((s) => s.conn);
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [roles, setRoles] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [seen, setSeen] = useState<Set<string> | null>(null);
  const [debounced, setDebounced] = useState(filters.query);

  useEffect(() => {
    const t = setTimeout(() => setDebounced(filters.query), 220);
    return () => clearTimeout(t);
  }, [filters.query]);

  useEffect(() => {
    let alive = true;
    api
      .search({
        query: debounced.trim() || undefined,
        role: filters.role || undefined,
        kind: filters.kind || undefined,
        capabilities: filters.dockable ? ["dockable"] : undefined,
      })
      .then(
        (r) => {
          if (!alive) return;
          // browsing: newest arrivals first; searching: keep relevance order from the registry
          const rows = debounced.trim()
            ? r.results
            : [...r.results].sort((a, b) => b.created_at.localeCompare(a.created_at) || a.id.localeCompare(b.id));
          setResults(rows);
          setError(null);
          setSeen((prev) => prev ?? new Set(r.results.map((x) => x.asset_ref)));
        },
        (e) => alive && setError(e.message),
      );
    return () => {
      alive = false;
    };
  }, [debounced, filters.role, filters.kind, filters.dockable, catalogVersion]);

  useEffect(() => {
    api.search({ limit: 100 }).then((r) => setRoles([...new Set(r.results.map((x) => x.role))].sort()), () => {});
  }, [catalogVersion]);

  const empty = useMemo(() => {
    if (filters.role === "cargo-airship" && filters.dockable) return "No cargo airship supports docking yet.";
    if (filters.query) return `Nothing in the library matches “${filters.query}”.`;
    return "No assets match these filters.";
  }, [filters]);

  const filtered = filters.query || filters.role || filters.dockable || filters.kind;
  const roleList = [...new Set([...roles, filters.role].filter(Boolean))];

  return (
    <section className="library" id="library" aria-label="Library">
      <div className="library-head">
        <h2>{filters.query ? `Results for “${filters.query}”` : "Explore the library"}</h2>
        {results && (
          <p>
            {results.length} {results.length === 1 ? "asset" : "assets"}
            {!filters.query && !filtered ? ", newest first" : ""}
          </p>
        )}
      </div>
      {!hasWebGL() && <div className="notice offline nogl">{NO_WEBGL_HELP} The library, notes and downloads still work.</div>}
      <div className="channels" role="group" aria-label="Filters">
        {(["", "model", "scene"] as const).map((k) => (
          <button key={k || "all"} className="chip" aria-pressed={filters.kind === k} onClick={() => setFilters({ ...filters, kind: k })}>
            {k === "" ? "Everything" : k === "model" ? "Models" : "Worlds"}
          </button>
        ))}
        <button className="chip" aria-pressed={filters.dockable} onClick={() => setFilters({ ...filters, dockable: !filters.dockable })}>
          Can dock
        </button>
        <span className="sep" aria-hidden="true" />
        {roleList.map((r) => (
          <button
            key={r}
            className="chip role"
            aria-pressed={filters.role === r}
            onClick={() => setFilters({ ...filters, role: filters.role === r ? "" : r })}
          >
            {r.replace(/-/g, " ")}
          </button>
        ))}
      </div>

      {error && conn === "offline" ? (
        <div className="notice offline">The exchange service is not answering. Start it with ./run.sh, and this page reconnects on its own.</div>
      ) : error ? (
        <div className="notice">{error}</div>
      ) : results === null ? (
        <div className="grid">
          {Array.from({ length: 10 }, (_, i) => (
            <div key={i} className="tile skeleton" />
          ))}
        </div>
      ) : results.length === 0 ? (
        <div className="empty">
          <p>{empty}</p>
          <button className="btn ghost" onClick={() => setFilters(NO_FILTERS)}>
            Clear filters
          </button>
        </div>
      ) : (
        <div className="grid">
          {results.map((r) => (
            <Tile key={r.asset_ref} item={r} fresh={!!seen && !seen.has(r.asset_ref)} />
          ))}
        </div>
      )}
    </section>
  );
}
