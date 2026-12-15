"""Agent Asset Exchange registry.

Stores immutable model and scene publications, live scene drafts and an
activity event log in one SQLite database. Every write path runs inside a
single ``BEGIN IMMEDIATE`` transaction so concurrent publishers and placers
across processes see one consistent result.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import struct
import threading
from pathlib import Path
from typing import Any

from . import docking

MAX_MODEL_BYTES = 8 * 1024 * 1024
MAX_MANIFEST_BYTES = 128 * 1024

_SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
_SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,100}$")
_REF = re.compile(r"^([a-z0-9][a-z0-9._-]{0,100})@((?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*))$")
_TOKEN = re.compile(r"[a-z0-9]+")

REQUIRED_FIELDS = (
    "id", "version", "kind", "title", "description", "author", "license",
    "role", "tags", "capabilities", "anchors", "context",
)
KINDS = ("model", "scene")

# Small, documented synonym groups. A query term in a group also matches the
# other members of the group.
SYNONYM_GROUPS = [
    {"harbor", "harbour", "skyport", "port", "dock", "pier"},
    {"airship", "blimp", "zeppelin", "dirigible", "vessel", "ship"},
    {"cute", "adorable", "kawaii", "sweet"},
    {"tree", "pine", "forest", "evergreen"},
    {"rock", "boulder", "stone", "basalt"},
    {"crate", "box", "cargo", "freight"},
    {"cat", "kitty", "kitten"},
    {"house", "home", "cottage", "hut"},
    {"food", "snack", "dessert", "treat"},
    {"light", "lamp", "beacon", "lighthouse"},
]

# Text ranking weights, in the order MCP.md specifies.
FIELD_WEIGHTS = (("role", 8), ("tags", 4), ("title", 2), ("description", 1))

DEFAULT_DRAFT_CAMERA = {"position": [13, 8, 15], "target": [1, 2.5, 0]}
DEFAULT_ENVIRONMENT = "skyport-clouds"


class ExchangeError(Exception):
    """A stable, agent-correctable error."""

    def __init__(self, code: str, message: str, *, field: str | None = None, ref: str | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field
        self.ref = ref

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.field:
            out["field"] = self.field
        if self.ref:
            out["ref"] = self.ref
        return out


# ---------------------------------------------------------------- helpers

def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def version_key(version: str) -> tuple[int, int, int]:
    a, b, c = version.split(".")
    return int(a), int(b), int(c)


def parse_ref(ref: Any, field: str = "asset_ref") -> tuple[str, str]:
    if not isinstance(ref, str):
        raise ExchangeError("asset_not_found", "asset ref must be a string of the form id@x.y.z", field=field)
    m = _REF.fullmatch(ref)
    if not m:
        raise ExchangeError("asset_not_found", f"asset ref must look like id@x.y.z, got {ref!r}", field=field, ref=ref)
    return m.group(1), m.group(2)


def _finite_vec3(value: Any) -> bool:
    return (
        isinstance(value, list) and len(value) == 3
        and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in value)
    )


def tokens(text: str) -> set[str]:
    return set(_TOKEN.findall(text.lower()))


def expand_terms(terms: set[str]) -> dict[str, set[str]]:
    """Map each query term to the set of words that count as a match for it."""
    out = {}
    for term in terms:
        forms = {term}
        for group in SYNONYM_GROUPS:
            if term in group:
                forms |= group
        out[term] = forms
    return out


def validate_glb(data: bytes) -> None:
    def bad(msg: str) -> ExchangeError:
        return ExchangeError("invalid_model", msg, field="model")

    if not isinstance(data, (bytes, bytearray)) or len(data) < 20:
        raise bad("model must be a binary GLB file")
    if len(data) > MAX_MODEL_BYTES:
        raise bad("model must be under 8 MiB")
    if data[:4] != b"glTF":
        raise bad("model is not a GLB (missing glTF magic)")
    version, total = struct.unpack_from("<II", data, 4)
    if version != 2:
        raise bad("model must be glTF 2.0")
    if total != len(data):
        raise bad("GLB header length does not match file size")
    offset, json_chunk, first = 12, None, True
    while offset + 8 <= len(data):
        length, kind = struct.unpack_from("<II", data, offset)
        offset += 8
        if offset + length > len(data):
            raise bad("truncated GLB chunk")
        chunk = data[offset:offset + length]
        offset += length
        if first and kind != 0x4E4F534A:
            raise bad("first GLB chunk must be JSON")
        first = False
        if kind == 0x4E4F534A:
            json_chunk = chunk
    if offset != len(data) or json_chunk is None:
        raise bad("GLB requires a JSON chunk")
    try:
        doc = json.loads(json_chunk.rstrip(b" \t\r\n\x00"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise bad("GLB JSON chunk is not valid JSON") from None
    if not isinstance(doc, dict):
        raise bad("GLB JSON chunk must be an object")
    for buf in doc.get("buffers", []) or []:
        if isinstance(buf, dict) and "uri" in buf:
            raise bad("GLB must not reference external buffers (uri)")
    for img in doc.get("images", []) or []:
        if isinstance(img, dict) and "uri" in img:
            raise bad("GLB must not reference external images (uri)")


def validate_manifest(manifest: Any) -> dict[str, Any]:
    def bad(field: str, msg: str) -> ExchangeError:
        return ExchangeError("invalid_manifest", msg, field=field)

    if not isinstance(manifest, dict):
        raise bad("manifest", "manifest must be a JSON object")
    missing = [k for k in REQUIRED_FIELDS if k not in manifest]
    if missing:
        raise bad(missing[0], f"missing manifest fields: {', '.join(missing)}")
    aid, version, kind = manifest["id"], manifest["version"], manifest["kind"]
    if not isinstance(aid, str) or not _SAFE_ID.fullmatch(aid):
        raise bad("id", "id must start with a lowercase letter or digit and contain only a-z 0-9 . _ -")
    if not isinstance(version, str) or not _SEMVER.fullmatch(version):
        raise bad("version", "version must be a semantic version x.y.z")
    if kind not in KINDS:
        raise bad("kind", "kind must be 'model' or 'scene'")
    for f in ("title", "description", "author", "license", "role"):
        if not isinstance(manifest[f], str) or not manifest[f].strip():
            raise bad(f, f"{f} must be a non-empty string")
    for f in ("tags", "capabilities"):
        if not isinstance(manifest[f], list) or not all(isinstance(x, str) and x for x in manifest[f]):
            raise bad(f, f"{f} must be a list of non-empty strings")
    if not isinstance(manifest["context"], dict):
        raise bad("context", "context must be a JSON object")
    anchors = manifest["anchors"]
    if not isinstance(anchors, dict):
        raise bad("anchors", "anchors must be an object keyed by anchor name")
    for name, anchor in anchors.items():
        where = f"anchors.{name}"
        if not isinstance(anchor, dict):
            raise bad(where, "anchor must be an object")
        if not isinstance(anchor.get("type"), str) or not anchor["type"]:
            raise bad(f"{where}.type", "anchor type must be a non-empty string")
        if not _finite_vec3(anchor.get("position")):
            raise bad(f"{where}.position", "anchor position must be three finite numbers in meters")
        out = anchor.get("outward")
        if not _finite_vec3(out):
            raise bad(f"{where}.outward", "anchor outward must be three finite numbers")
        if abs(out[1]) > 1e-3 or abs(math.hypot(out[0], out[2]) - 1.0) > 1e-3:
            raise bad(f"{where}.outward", "anchor outward must be a horizontal unit vector (y = 0, length 1)")
    if kind == "model" and "dockable" in manifest["capabilities"]:
        if not any(a["type"] == "boarding-door" for a in anchors.values()):
            raise bad("anchors", "a dockable model needs at least one anchor of type 'boarding-door'")
    if kind == "scene" and (anchors or manifest["capabilities"]):
        raise bad("anchors", "a scene manifest must have empty anchors and capabilities")
    try:
        encoded = canonical_json(manifest)
    except (TypeError, ValueError):
        raise bad("manifest", "manifest must be JSON serializable with finite numbers") from None
    if len(encoded.encode()) > MAX_MANIFEST_BYTES:
        raise bad("manifest", "manifest is larger than 128 KiB")
    return manifest


def _summary(manifest: dict[str, Any], sha256: str, size: int) -> dict[str, Any]:
    return {
        "asset_ref": f"{manifest['id']}@{manifest['version']}",
        "id": manifest["id"],
        "version": manifest["version"],
        "kind": manifest["kind"],
        "title": manifest["title"],
        "description": manifest["description"],
        "author": manifest["author"],
        "license": manifest["license"],
        "role": manifest["role"],
        "tags": manifest["tags"],
        "capabilities": manifest["capabilities"],
        "anchor_names": sorted(manifest["anchors"]),
        "sha256": sha256,
        "size": size,
    }


# ---------------------------------------------------------------- registry

class Registry:
    def __init__(self, db_path: str | Path = "exchange.db") -> None:
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.db_path, timeout=30, isolation_level=None, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA busy_timeout=30000")
        self._db.executescript("""
        CREATE TABLE IF NOT EXISTS publications (
            asset_id TEXT NOT NULL, version TEXT NOT NULL,
            v_major INTEGER NOT NULL, v_minor INTEGER NOT NULL, v_patch INTEGER NOT NULL,
            kind TEXT NOT NULL, manifest TEXT NOT NULL, payload BLOB NOT NULL,
            sha256 TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            PRIMARY KEY (asset_id, version)
        );
        CREATE TABLE IF NOT EXISTS events (
            cursor INTEGER PRIMARY KEY AUTOINCREMENT,
            at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            actor TEXT NOT NULL, tool TEXT NOT NULL, ok INTEGER NOT NULL DEFAULT 1,
            details TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS drafts (
            draft_id TEXT PRIMARY KEY, revision INTEGER NOT NULL,
            camera TEXT NOT NULL, environment TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );
        CREATE TABLE IF NOT EXISTS draft_instances (
            draft_id TEXT NOT NULL, instance_id TEXT NOT NULL, seq INTEGER NOT NULL,
            asset_ref TEXT NOT NULL, transform TEXT NOT NULL, attachment TEXT,
            PRIMARY KEY (draft_id, instance_id)
        );
        """)

    def close(self) -> None:
        self._db.close()

    # -- transactions

    def _tx(self):
        registry = self

        class _Tx:
            def __enter__(self_inner):
                registry._lock.acquire()
                registry._db.execute("BEGIN IMMEDIATE")
                return registry._db

            def __exit__(self_inner, exc_type, exc, tb):
                try:
                    registry._db.execute("COMMIT" if exc_type is None else "ROLLBACK")
                finally:
                    registry._lock.release()
                return False

        return _Tx()

    def _read(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    @staticmethod
    def _emit(db: sqlite3.Connection, actor: str | None, tool: str, details: dict[str, Any], ok: bool = True) -> int | None:
        if not actor:
            return None
        cur = db.execute("INSERT INTO events(actor, tool, ok, details) VALUES (?,?,?,?)",
                         (actor, tool, 1 if ok else 0, canonical_json(details)))
        return cur.lastrowid

    def record_event(self, actor: str | None, tool: str, details: dict[str, Any], ok: bool = True) -> int | None:
        if not actor:
            return None
        with self._tx() as db:
            return self._emit(db, actor, tool, details, ok)

    # -- publish

    def publish(self, manifest: Any, *, model: bytes | None = None, recipe: Any = None,
                actor: str | None = None) -> dict[str, Any]:
        manifest = validate_manifest(manifest)
        kind = manifest["kind"]
        aid, version = manifest["id"], manifest["version"]
        ref = f"{aid}@{version}"
        if kind == "model":
            if recipe is not None or model is None:
                raise ExchangeError("invalid_manifest", "a model manifest needs model bytes and no recipe", field="kind")
            validate_glb(model)
            payload = bytes(model)
        else:
            if model is not None or recipe is None:
                raise ExchangeError("invalid_manifest", "a scene manifest needs a recipe and no model", field="kind")
            payload = None  # computed inside the transaction after reference checks
        manifest_text = canonical_json(manifest)
        major, minor, patch = version_key(version)

        with self._tx() as db:
            if kind == "scene":
                recipe = self._validate_recipe(db, recipe)
                payload = canonical_json(recipe).encode()
            digest = hashlib.sha256(payload).hexdigest()
            row = db.execute("SELECT manifest, sha256 FROM publications WHERE asset_id=? AND version=?",
                             (aid, version)).fetchone()
            if row:
                if row["sha256"] != digest:
                    raise ExchangeError("version_conflict", f"{ref} already exists with different {'model bytes' if kind == 'model' else 'recipe'}; publish a new version", field="version", ref=ref)
                if row["manifest"] != manifest_text:
                    raise ExchangeError("version_conflict", f"{ref} already exists with a different manifest; publish a new version", field="version", ref=ref)
                created = False
            else:
                db.execute(
                    "INSERT INTO publications(asset_id, version, v_major, v_minor, v_patch, kind, manifest, payload, sha256)"
                    " VALUES (?,?,?,?,?,?,?,?,?)",
                    (aid, version, major, minor, patch, kind, manifest_text, payload, digest))
                created = True
                self._emit(db, actor, "publish_asset", {
                    "asset_ref": ref, "kind": kind, "title": manifest["title"], "role": manifest["role"],
                    "sha256": digest})
        return {"asset_ref": ref, "sha256": digest, "size": len(payload), "kind": kind, "created": created}

    def _validate_recipe(self, db: sqlite3.Connection, recipe: Any) -> dict[str, Any]:
        def bad(field: str, msg: str, ref: str | None = None) -> ExchangeError:
            return ExchangeError("invalid_manifest", msg, field=field, ref=ref)

        if not isinstance(recipe, dict):
            raise bad("recipe", "recipe must be an object")
        instances = recipe.get("instances")
        if not isinstance(instances, list):
            raise bad("recipe.instances", "recipe.instances must be a list")
        seen = set()
        for i, inst in enumerate(instances):
            where = f"recipe.instances[{i}]"
            if not isinstance(inst, dict):
                raise bad(where, "instance must be an object")
            iid = inst.get("instance_id")
            if not isinstance(iid, str) or not iid or iid in seen:
                raise bad(f"{where}.instance_id", "instance_id must be a unique non-empty string")
            seen.add(iid)
            ref = inst.get("asset_ref")
            aid, ver = parse_ref(ref, f"{where}.asset_ref")
            row = db.execute("SELECT kind FROM publications WHERE asset_id=? AND version=?", (aid, ver)).fetchone()
            if not row:
                raise ExchangeError("asset_not_found", f"recipe references unknown model {ref}", field=f"{where}.asset_ref", ref=ref)
            if row["kind"] != "model":
                raise bad(f"{where}.asset_ref", f"{ref} is a scene; recipes may only reference models", ref)
            tf = inst.get("transform")
            if not isinstance(tf, dict) or not _finite_vec3(tf.get("position")) \
                    or not isinstance(tf.get("yaw_deg"), (int, float)) or isinstance(tf.get("yaw_deg"), bool) \
                    or not math.isfinite(tf["yaw_deg"]):
                raise bad(f"{where}.transform", "transform needs position [x,y,z] and finite yaw_deg")
            att = inst.get("attachment")
            if att is not None and not isinstance(att, dict):
                raise bad(f"{where}.attachment", "attachment must be an object when present")
        cam = recipe.get("camera")
        if not isinstance(cam, dict) or not _finite_vec3(cam.get("position")) or not _finite_vec3(cam.get("target")):
            raise bad("recipe.camera", "camera needs position and target as [x,y,z]")
        if not isinstance(recipe.get("environment"), str) or not recipe["environment"]:
            raise bad("recipe.environment", "environment must be a non-empty string")
        return recipe

    # -- reads

    def _latest_rows(self, kind: str | None = None) -> list[sqlite3.Row]:
        sql = """
        SELECT asset_id, version, kind, manifest, sha256, length(payload) AS size, created_at FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY asset_id ORDER BY v_major DESC, v_minor DESC, v_patch DESC) AS rn
            FROM publications)
        WHERE rn = 1""" + (" AND kind = ?" if kind else "") + " ORDER BY asset_id"
        return self._read(sql, (kind,) if kind else ())

    def search(self, query: str | None = None, *, role: str | None = None,
               required_capabilities: list[str] | None = None, kind: str | None = None,
               limit: int = 10, actor: str | None = None) -> dict[str, Any]:
        if kind is not None and kind not in KINDS:
            raise ExchangeError("invalid_manifest", "kind filter must be 'model' or 'scene'", field="kind")
        try:
            limit = max(1, min(int(limit), 100))
        except (TypeError, ValueError):
            limit = 10
        caps = [c for c in (required_capabilities or []) if isinstance(c, str) and c]
        qterms = tokens(query or "")
        expanded = expand_terms(qterms)
        scored = []
        for row in self._latest_rows(kind):
            m = json.loads(row["manifest"])
            if role and m["role"] != role:
                continue
            if any(c not in m["capabilities"] for c in caps):
                continue
            matched: dict[str, list[str]] = {}
            score = 0
            if qterms:
                fields = {
                    "role": tokens(m["role"].replace("-", " ")) | {m["role"].lower()},
                    "tags": set().union(*[tokens(t) | {t.lower()} for t in m["tags"]]) if m["tags"] else set(),
                    "title": tokens(m["title"]),
                    "description": tokens(m["description"]),
                }
                for fname, weight in FIELD_WEIGHTS:
                    hits = sorted(t for t, forms in expanded.items() if forms & fields[fname])
                    if hits:
                        matched[fname] = hits
                        score += weight * len(hits)
                if not matched:
                    continue
            item = _summary(m, row["sha256"], row["size"])
            item["score"] = score
            item["matched"] = matched
            item["created_at"] = row["created_at"]
            scored.append(item)
        scored.sort(key=lambda x: (-x["score"], x["id"]))
        results = scored[:limit]
        filters = {"query": query or "", "role": role, "required_capabilities": caps, "kind": kind, "limit": limit}
        self.record_event(actor, "search_assets", {"filters": filters, "result_count": len(results),
                                                   "refs": [r["asset_ref"] for r in results]})
        return {"results": results, "total": len(scored), "filters": filters}

    def _row(self, asset_id: str, version: str | None) -> sqlite3.Row:
        if version:
            rows = self._read("SELECT * FROM publications WHERE asset_id=? AND version=?", (asset_id, version))
        else:
            rows = self._read("SELECT * FROM publications WHERE asset_id=? ORDER BY v_major DESC, v_minor DESC, v_patch DESC LIMIT 1", (asset_id,))
        if not rows:
            ref = f"{asset_id}@{version}" if version else asset_id
            raise ExchangeError("asset_not_found", f"no published asset {ref}", ref=ref, field="id")
        return rows[0]

    def get(self, asset_id: str, version: str | None = None, *, actor: str | None = None) -> dict[str, Any]:
        row = self._row(asset_id, version)
        m = json.loads(row["manifest"])
        ref = f"{row['asset_id']}@{row['version']}"
        out: dict[str, Any] = {
            "asset_ref": ref, "sha256": row["sha256"], "size": len(row["payload"]),
            "created_at": row["created_at"], "manifest": m,
        }
        if row["kind"] == "scene":
            recipe = json.loads(row["payload"])
            out["recipe"] = recipe
            out["credits"] = self._credits(recipe)
        out["versions"] = [r["version"] for r in self._read(
            "SELECT version FROM publications WHERE asset_id=? ORDER BY v_major DESC, v_minor DESC, v_patch DESC",
            (row["asset_id"],))]
        self.record_event(actor, "get_asset", {"asset_ref": ref, "kind": row["kind"]})
        return out

    def _credits(self, recipe: dict[str, Any]) -> list[dict[str, Any]]:
        credits, seen = [], set()
        for inst in recipe.get("instances", []):
            ref = inst["asset_ref"]
            if ref in seen:
                continue
            seen.add(ref)
            aid, ver = parse_ref(ref)
            m = json.loads(self._row(aid, ver)["manifest"])
            credits.append({"asset_ref": ref, "title": m["title"], "author": m["author"], "license": m["license"]})
        return credits

    def model_bytes(self, asset_id: str, version: str) -> tuple[bytes, str]:
        row = self._row(asset_id, version)
        if row["kind"] != "model":
            raise ExchangeError("asset_not_found", f"{asset_id}@{version} is a scene, not a model", ref=f"{asset_id}@{version}")
        return bytes(row["payload"]), row["sha256"]

    def events(self, after: int = 0, limit: int = 200) -> dict[str, Any]:
        rows = self._read("SELECT * FROM events WHERE cursor > ? ORDER BY cursor LIMIT ?", (int(after), max(1, min(int(limit), 500))))
        items = [{"cursor": r["cursor"], "at": r["at"], "actor": r["actor"], "tool": r["tool"],
                  "ok": bool(r["ok"]), "details": json.loads(r["details"])} for r in rows]
        last = self._read("SELECT COALESCE(MAX(cursor), 0) AS c FROM events")[0]["c"]
        return {"events": items, "cursor": items[-1]["cursor"] if items else max(int(after), 0), "latest": last}

    def stats(self) -> dict[str, Any]:
        rows = self._latest_rows()
        authors = {json.loads(r["manifest"])["author"] for r in rows}
        return {
            "models": sum(1 for r in rows if r["kind"] == "model"),
            "scenes": sum(1 for r in rows if r["kind"] == "scene"),
            "publications": self._read("SELECT COUNT(*) AS c FROM publications")[0]["c"],
            "authors": sorted(authors),
        }

    # -- drafts

    def ensure_draft(self, draft_id: str, *, camera: dict | None = None, environment: str | None = None,
                     reset: bool = False) -> None:
        with self._tx() as db:
            if reset:
                db.execute("DELETE FROM draft_instances WHERE draft_id=?", (draft_id,))
                db.execute("DELETE FROM drafts WHERE draft_id=?", (draft_id,))
            db.execute("INSERT OR IGNORE INTO drafts(draft_id, revision, camera, environment) VALUES (?,?,?,?)",
                       (draft_id, 0, canonical_json(camera or DEFAULT_DRAFT_CAMERA), environment or DEFAULT_ENVIRONMENT))

    def _draft(self, db: sqlite3.Connection, draft_id: str) -> tuple[sqlite3.Row, list[sqlite3.Row]]:
        d = db.execute("SELECT * FROM drafts WHERE draft_id=?", (draft_id,)).fetchone()
        if not d:
            raise ExchangeError("draft_not_found", f"no draft named {draft_id!r}", field="draft_id")
        inst = db.execute("SELECT * FROM draft_instances WHERE draft_id=? ORDER BY seq", (draft_id,)).fetchall()
        return d, inst

    def _manifest_for(self, db: sqlite3.Connection, ref: str, field: str) -> dict[str, Any]:
        aid, ver = parse_ref(ref, field)
        row = db.execute("SELECT kind, manifest FROM publications WHERE asset_id=? AND version=?", (aid, ver)).fetchone()
        if not row:
            raise ExchangeError("asset_not_found", f"no published model {ref}; use an exact ref from search_assets", field=field, ref=ref)
        if row["kind"] != "model":
            raise ExchangeError("invalid_placement", f"{ref} is a scene; only models can be placed", field=field, ref=ref)
        return json.loads(row["manifest"])

    def get_scene(self, draft_id: str, *, actor: str | None = None) -> dict[str, Any]:
        with self._lock:
            d, inst = self._draft(self._db, draft_id)
            instances, anchors = [], []
            for r in inst:
                tf = json.loads(r["transform"])
                item = {"instance_id": r["instance_id"], "asset_ref": r["asset_ref"], "transform": tf}
                if r["attachment"]:
                    item["attachment"] = json.loads(r["attachment"])
                instances.append(item)
                m = self._manifest_for(self._db, r["asset_ref"], "asset_ref")
                for name, a in sorted(m["anchors"].items()):
                    pos, out = docking.anchor_world(tf, a)
                    anchors.append({"instance_id": r["instance_id"], "anchor": name, "type": a["type"],
                                    "world_position": pos, "world_outward": out})
            result = {
                "draft_id": draft_id, "revision": d["revision"], "updated_at": d["updated_at"],
                "recipe": {"instances": instances, "camera": json.loads(d["camera"]), "environment": d["environment"]},
                "anchors": anchors,
            }
        self.record_event(actor, "get_scene", {"draft_id": draft_id, "revision": d["revision"], "instances": len(instances)})
        return result

    def place(self, draft_id: str, instance_id: str, asset_ref: str, *, transform: dict | None = None,
              attachment: dict | None = None, actor: str | None = None) -> dict[str, Any]:
        if not isinstance(instance_id, str) or not instance_id.strip():
            raise ExchangeError("invalid_placement", "instance_id must be a non-empty string", field="instance_id")
        if (transform is None) == (attachment is None):
            raise ExchangeError("invalid_placement", "pass exactly one of transform or attachment", field="transform")
        with self._tx() as db:
            d, inst = self._draft(db, draft_id)
            src = self._manifest_for(db, asset_ref, "asset_ref")
            if transform is not None:
                tf = docking.normalize_transform(transform)
                att = None
            else:
                att, tf = self._resolve_attachment(db, draft_id, instance_id, src, asset_ref, attachment, inst)
            existing = next((r for r in inst if r["instance_id"] == instance_id), None)
            tf_text, att_text = canonical_json(tf), canonical_json(att) if att else None
            if existing and existing["asset_ref"] == asset_ref and existing["transform"] == tf_text \
                    and existing["attachment"] == att_text:
                revision, changed = d["revision"], False
            else:
                revision, changed = d["revision"] + 1, True
                seq = existing["seq"] if existing else (max((r["seq"] for r in inst), default=0) + 1)
                db.execute("INSERT OR REPLACE INTO draft_instances(draft_id, instance_id, seq, asset_ref, transform, attachment)"
                           " VALUES (?,?,?,?,?,?)", (draft_id, instance_id, seq, asset_ref, tf_text, att_text))
                db.execute("UPDATE drafts SET revision=?, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE draft_id=?",
                           (revision, draft_id))
            details = {"draft_id": draft_id, "instance_id": instance_id, "asset_ref": asset_ref,
                       "revision": revision, "changed": changed, "transform": tf}
            if att:
                details["attachment"] = att
            self._emit(db, actor, "place_asset", details)
        out = {"draft_id": draft_id, "instance_id": instance_id, "asset_ref": asset_ref,
               "transform": tf, "revision": revision, "changed": changed}
        if att:
            out["attachment"] = att
        return out

    def _resolve_attachment(self, db, draft_id, instance_id, src, asset_ref, attachment, inst):
        def bad(field: str, msg: str) -> ExchangeError:
            return ExchangeError("invalid_placement", msg, field=field, ref=asset_ref)

        if not isinstance(attachment, dict):
            raise bad("attachment", "attachment must be an object")
        sname, tinst, tname = attachment.get("source_anchor"), attachment.get("target_instance"), attachment.get("target_anchor")
        if not all(isinstance(x, str) and x for x in (sname, tinst, tname)):
            raise bad("attachment", "attachment needs source_anchor, target_instance and target_anchor")
        if tinst == instance_id:
            raise bad("attachment.target_instance", "an instance cannot attach to itself")
        if sname not in src["anchors"]:
            raise bad("attachment.source_anchor", f"{asset_ref} has no anchor {sname!r}; available: {sorted(src['anchors'])}")
        target_row = next((r for r in inst if r["instance_id"] == tinst), None)
        if not target_row:
            raise bad("attachment.target_instance", f"draft {draft_id!r} has no instance {tinst!r}")
        tgt = self._manifest_for(db, target_row["asset_ref"], "attachment.target_instance")
        if tname not in tgt["anchors"]:
            raise bad("attachment.target_anchor", f"{target_row['asset_ref']} has no anchor {tname!r}; available: {sorted(tgt['anchors'])}")
        sa, ta = src["anchors"][sname], tgt["anchors"][tname]
        if not docking.compatible(sa["type"], ta["type"]):
            raise bad("attachment.source_anchor", f"anchor types {sa['type']!r} and {ta['type']!r} do not mate; dock a 'boarding-door' onto a 'berth'")
        tf = docking.dock(json.loads(target_row["transform"]), ta, sa)
        return {"source_anchor": sname, "target_instance": tinst, "target_anchor": tname}, tf
