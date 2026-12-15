import { useSyncExternalStore } from "react";

export type Route =
  | { name: "library" }
  | { name: "live" }
  | { name: "asset"; ref: string }
  | { name: "scene"; ref: string };

function parse(path: string): Route {
  const p = decodeURIComponent(path);
  let m = p.match(/^\/asset\/(.+)$/);
  if (m) return { name: "asset", ref: m[1] };
  m = p.match(/^\/scene\/(.+)$/);
  if (m) return { name: "scene", ref: m[1] };
  if (p === "/live") return { name: "live" };
  return { name: "library" };
}

const listeners = new Set<() => void>();
window.addEventListener("popstate", () => listeners.forEach((l) => l()));

export function navigate(path: string) {
  if (path === location.pathname) return;
  history.pushState(null, "", path);
  listeners.forEach((l) => l());
}

export function useRoute(): Route {
  const path = useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => location.pathname,
  );
  return parse(path);
}

export function linkProps(path: string) {
  return {
    href: path,
    onClick: (e: React.MouseEvent) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
      e.preventDefault();
      navigate(path);
    },
  };
}
