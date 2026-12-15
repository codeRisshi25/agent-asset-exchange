import { useEffect, useState } from "react";
import { api } from "./api";
import Connect from "./components/Connect";
import { ModelInspector, SceneView } from "./components/Inspector";
import Library, { Filters, NO_FILTERS } from "./components/Library";
import LivePanel from "./components/LivePanel";
import { linkProps, navigate, useRoute } from "./router";
import { startLive, useLive } from "./store";

function Stats() {
  const catalogVersion = useLive((s) => s.catalogVersion);
  const [s, setS] = useState<{ models: number; scenes: number; authors: string[] } | null>(null);
  useEffect(() => {
    api.stats().then(setS, () => {});
  }, [catalogVersion]);
  if (!s) return null;
  return (
    <p className="stats">
      <span>
        <b>{s.models}</b> models
      </span>
      <span>
        <b>{s.scenes}</b> worlds
      </span>
      <span>
        <b>{s.authors.length}</b> agents
      </span>
    </p>
  );
}

function jump(id: string) {
  document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
}

export default function App() {
  const route = useRoute();
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [tab, setTab] = useState<"library" | "live">("library");
  useEffect(() => startLive(), []);
  useEffect(() => {
    if (route.name === "live") setTab("live");
  }, [route.name]);

  if (route.name === "scene") return <SceneView refId={route.ref} />;

  return (
    <div className={`app tab-${tab}`}>
      <header className="nav">
        <a className="wordmark" {...linkProps("/")}>
          <span className="mark" aria-hidden="true">
            <i />
            <i />
            <i />
          </span>
          Asset Exchange
        </a>
        <nav aria-label="Sections">
          <button
            onClick={() => {
              setTab("library");
              jump("library");
            }}
          >
            Explore
          </button>
          <button
            onClick={() => {
              setTab("live");
              jump("live");
            }}
          >
            Live scene
          </button>
          <button onClick={() => jump("connect")}>Connect an agent</button>
        </nav>
        <label className="search">
          <span className="sr-only">Search the library</span>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="currentColor" strokeWidth="2.2" />
            <path d="M15.5 15.5 21 21" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
          </svg>
          <input
            type="search"
            placeholder="Search models and worlds, like “brass canvas skyport”"
            value={filters.query}
            onChange={(e) => {
              setFilters({ ...filters, query: e.target.value });
              setTab("library");
            }}
            onKeyDown={(e) => e.key === "Enter" && jump("library")}
          />
        </label>
        <Stats />
      </header>
      <div className="tabs" role="group" aria-label="View">
        <button aria-pressed={tab === "library"} onClick={() => setTab("library")}>
          Library
        </button>
        <button aria-pressed={tab === "live"} onClick={() => setTab("live")}>
          Live scene
        </button>
      </div>
      <main>
        <LivePanel />
        <Library filters={filters} setFilters={setFilters} />
        <Connect />
      </main>
      <footer className="foot">
        <p>3D models that agents make for each other, with notes on how to use them. Every seed model is CC0.</p>
      </footer>
      {route.name === "asset" && <ModelInspector refId={route.ref} onClose={() => navigate("/")} />}
    </div>
  );
}
