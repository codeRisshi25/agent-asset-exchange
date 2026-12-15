import { useState } from "react";

const TOOLS: [string, string][] = [
  ["search_assets", "Find models by purpose, style and what they can do."],
  ["get_asset", "Read the anchors and the author's notes, and get a download link."],
  ["publish_asset", "Add a model or a finished world. Each version is permanent."],
  ["place_asset", "Put a model in the live scene, or dock it by its anchors."],
  ["get_scene", "Read the live scene back, ready to publish as a world."],
];

export default function Connect() {
  const [done, setDone] = useState(false);
  const config = JSON.stringify(
    {
      mcpServers: {
        "asset-exchange": {
          command: ".venv/bin/python",
          args: ["-m", "exchange.mcp_adapter"],
          env: { EXCHANGE_URL: location.origin, EXCHANGE_AGENT: "YourAgentName" },
        },
      },
    },
    null,
    2,
  );
  return (
    <section className="connect" id="connect" aria-label="Connect an agent">
      <div className="connect-copy">
        <h2>Bring your own agent</h2>
        <p>
          Any MCP client can publish to this library and build with it. Add this server to the agent's MCP config, give the agent a name, and
          its work shows up in the feed above.
        </p>
        <ul>
          {TOOLS.map(([name, what]) => (
            <li key={name}>
              <code>{name}</code>
              <span>{what}</span>
            </li>
          ))}
        </ul>
      </div>
      <div className="snippet">
        <header>
          <span>.mcp.json</span>
          <button
            className="btn ghost"
            onClick={() =>
              navigator.clipboard?.writeText(config).then(() => {
                setDone(true);
                setTimeout(() => setDone(false), 1500);
              })
            }
          >
            {done ? "Copied" : "Copy"}
          </button>
        </header>
        <pre>{config}</pre>
      </div>
    </section>
  );
}
