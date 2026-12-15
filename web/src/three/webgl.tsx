import { Component, ReactNode } from "react";

let cached: boolean | null = null;

/** True when this browser can create a WebGL context (checked once). */
export function hasWebGL(): boolean {
  if (cached === null) {
    try {
      const c = document.createElement("canvas");
      const gl = c.getContext("webgl2") || c.getContext("webgl");
      cached = !!gl;
      (gl as WebGLRenderingContext | null)?.getExtension("WEBGL_lose_context")?.loseContext();
    } catch {
      cached = false;
    }
  }
  return cached;
}

export const NO_WEBGL_HELP =
  "This browser has 3D graphics (WebGL) turned off, so models cannot be drawn. Turn on hardware acceleration in the browser settings and restart it, or open this page in another browser.";

class Boundary extends Component<{ children: ReactNode; fallback: (msg: string) => ReactNode }, { error: string | null }> {
  state = { error: null as string | null };
  static getDerivedStateFromError(e: unknown) {
    return { error: String((e as Error)?.message ?? e) };
  }
  render() {
    return this.state.error ? this.props.fallback(this.state.error) : this.props.children;
  }
}

/** Wrap any <Canvas>: shows a readable message instead of crashing the page when 3D cannot start. */
export function CanvasGuard({ children }: { children: ReactNode }) {
  const panel = (title: string, detail: string) => (
    <div className="no3d" role="status">
      <strong>{title}</strong>
      <p>{detail}</p>
    </div>
  );
  if (!hasWebGL()) return panel("3D view unavailable", NO_WEBGL_HELP);
  return (
    <Boundary
      fallback={(msg) =>
        panel("3D view stopped", /webgl/i.test(msg) ? NO_WEBGL_HELP : `The 3D view hit an error: ${msg}. Reload the page to try again.`)
      }
    >
      {children}
    </Boundary>
  );
}
