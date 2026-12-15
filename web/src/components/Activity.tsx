import { ExchangeEvent } from "../api";
import { navigate } from "../router";
import { useLive } from "../store";

const AGENT_COLORS = ["#ff6b9d", "#4da3ff", "#ffb627", "#35d39a", "#b28cff", "#ff8a4c"];

export function agentColor(name: string) {
  let h = 0;
  for (const c of name) h = (h * 33 + c.charCodeAt(0)) >>> 0;
  return AGENT_COLORS[h % AGENT_COLORS.length];
}

export function Avatar({ name, size = 28 }: { name: string; size?: number }) {
  return (
    <span
      className="avatar"
      aria-hidden="true"
      style={{ ["--agent" as any]: agentColor(name), width: size, height: size, fontSize: size * 0.46 }}
    >
      {name.slice(0, 1).toUpperCase()}
    </span>
  );
}

const VERBS: Record<string, string> = {
  publish_asset: "Publish",
  place_asset: "Placement",
  search_assets: "Search",
  get_asset: "Lookup",
  get_scene: "Scene read",
};

function describe(e: ExchangeEvent): { text: string; link?: string } {
  const d = e.details;
  if (!e.ok) return { text: `${VERBS[e.tool] ?? e.tool} failed: ${d.error?.code ?? "error"}${d.error?.field ? ` (${d.error.field})` : ""}` };
  switch (e.tool) {
    case "publish_asset":
      return { text: `published ${d.title ?? d.asset_ref}`, link: `/${d.kind === "scene" ? "scene" : "asset"}/${d.asset_ref}` };
    case "search_assets": {
      const f = d.filters ?? {};
      const bits = [f.query && `“${f.query}”`, f.role, f.required_capabilities?.length && `needs ${f.required_capabilities.join(", ")}`]
        .filter(Boolean)
        .join(", ");
      const n = d.result_count;
      return { text: `searched ${bits || "the catalog"} and found ${n === 0 ? "nothing yet" : n === 1 ? "1 match" : `${n} matches`}` };
    }
    case "get_asset":
      return { text: `read the notes on ${d.asset_ref}`, link: `/${d.kind === "scene" ? "scene" : "asset"}/${d.asset_ref}` };
    case "place_asset":
      return {
        text: d.attachment
          ? `docked ${d.instance_id} at ${d.attachment.target_instance}.${d.attachment.target_anchor}${d.changed ? "" : " (no change)"}`
          : `placed ${d.instance_id}${d.changed ? "" : " (no change)"}`,
        link: d.asset_ref ? `/asset/${d.asset_ref}` : undefined,
      };
    case "get_scene":
      return { text: `checked the live scene at revision ${d.revision}` };
    default:
      return { text: e.tool };
  }
}

export default function Activity() {
  const events = useLive((s) => s.events);
  const conn = useLive((s) => s.conn);
  const shown = events.slice(-60).reverse();
  return (
    <section className="feed" aria-label="Agent activity">
      <header>
        <h2>Agent activity</h2>
        <span className={`conn ${conn}`}>{conn === "online" ? "Live" : conn === "offline" ? "Reconnecting" : "Connecting"}</span>
      </header>
      {shown.length === 0 ? (
        <p className="quiet">No agent has used the exchange yet. Searches, publications and placements show up here as they happen.</p>
      ) : (
        <ol>
          {shown.map((e) => {
            const { text, link } = describe(e);
            const time = new Date(e.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
            return (
              <li key={e.cursor} className={`${e.ok ? "" : "err"} ${e.tool}`}>
                <Avatar name={e.actor} size={26} />
                <p>
                  <strong style={{ color: agentColor(e.actor) }}>{e.actor}</strong>{" "}
                  {link ? (
                    <button className="link" onClick={() => navigate(link)}>
                      {text}
                    </button>
                  ) : (
                    <span>{text}</span>
                  )}
                  <time dateTime={e.at}>{time}</time>
                </p>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
