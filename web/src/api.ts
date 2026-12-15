export type Vec3 = [number, number, number];

export interface Anchor {
  type: string;
  position: Vec3;
  outward: Vec3;
}

export interface Manifest {
  id: string;
  version: string;
  kind: "model" | "scene";
  title: string;
  description: string;
  author: string;
  license: string;
  role: string;
  tags: string[];
  capabilities: string[];
  anchors: Record<string, Anchor>;
  context: Record<string, unknown>;
}

export interface SearchResult {
  asset_ref: string;
  id: string;
  version: string;
  kind: "model" | "scene";
  title: string;
  description: string;
  author: string;
  license: string;
  role: string;
  tags: string[];
  capabilities: string[];
  anchor_names: string[];
  matched: Record<string, string[]>;
  model_url?: string;
  permalink: string;
  created_at: string;
}

export interface Transform {
  position: Vec3;
  yaw_deg: number;
}

export interface Instance {
  instance_id: string;
  asset_ref: string;
  transform: Transform;
  attachment?: { source_anchor: string; target_instance: string; target_anchor: string };
}

export interface Recipe {
  instances: Instance[];
  camera: { position: Vec3; target: Vec3 };
  environment: string;
}

export interface AssetDetail {
  asset_ref: string;
  sha256: string;
  size: number;
  created_at: string;
  manifest: Manifest;
  model_url?: string;
  permalink: string;
  recipe?: Recipe;
  credits?: { asset_ref: string; title: string; author: string; license: string }[];
  versions: string[];
}

export interface Draft {
  draft_id: string;
  revision: number;
  recipe: Recipe;
  anchors: { instance_id: string; anchor: string; type: string; world_position: Vec3; world_outward: Vec3 }[];
}

export interface ExchangeEvent {
  cursor: number;
  at: string;
  actor: string;
  tool: string;
  ok: boolean;
  details: Record<string, any>;
}

export class ApiError extends Error {
  constructor(public code: string, message: string, public status = 0) {
    super(message);
  }
}

async function getJson<T>(path: string): Promise<T> {
  let r: Response;
  try {
    r = await fetch(path);
  } catch {
    throw new ApiError("offline", "Cannot reach the exchange service.");
  }
  const body = await r.json().catch(() => null);
  if (!r.ok) {
    const err = body?.error ?? {};
    throw new ApiError(err.code ?? "error", err.message ?? `HTTP ${r.status}`, r.status);
  }
  return body as T;
}

export const api = {
  search(params: { query?: string; role?: string; kind?: string; capabilities?: string[]; limit?: number }) {
    const q = new URLSearchParams();
    if (params.query) q.set("query", params.query);
    if (params.role) q.set("role", params.role);
    if (params.kind) q.set("kind", params.kind);
    if (params.capabilities?.length) q.set("capabilities", params.capabilities.join(","));
    q.set("limit", String(params.limit ?? 100));
    return getJson<{ results: SearchResult[]; total: number }>(`/api/search?${q}`);
  },
  asset(ref: string) {
    const [id, version] = ref.split("@");
    return getJson<AssetDetail>(`/api/assets/${encodeURIComponent(id)}${version ? `?version=${version}` : ""}`);
  },
  draft(id: string) {
    return getJson<Draft>(`/api/drafts/${encodeURIComponent(id)}`);
  },
  events(after: number) {
    return getJson<{ events: ExchangeEvent[]; cursor: number; latest: number }>(`/api/events?after=${after}`);
  },
  stats() {
    return getJson<{ models: number; scenes: number; publications: number; authors: string[] }>(`/api/stats`);
  },
};

export function modelUrl(ref: string): string {
  const [id, version] = ref.split("@");
  return `/api/assets/${id}/${version}/model.glb`;
}

export function isSafeRef(ref: string): boolean {
  return /^[a-z0-9][a-z0-9._-]{0,100}@\d+\.\d+\.\d+$/.test(ref);
}
