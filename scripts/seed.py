"""Seed the library from assets/catalog/*.json + *.glb. Idempotent: re-running creates nothing new.

Usage: python -m scripts.seed [--db data/exchange.db] [--only id ...] [--reset-draft]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from exchange.registry import ExchangeError, Registry

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "assets" / "catalog"


def seed(db: str, only: list[str] | None = None, reset_draft: bool = False) -> int:
    reg = Registry(db)
    created = 0
    for mpath in sorted(CATALOG.glob("*.json")):
        manifest = json.loads(mpath.read_text())
        if only and manifest["id"] not in only:
            continue
        glb = mpath.with_suffix(".glb")
        try:
            out = reg.publish(manifest, model=glb.read_bytes())
        except ExchangeError as exc:
            print(f"  ! {mpath.name}: {exc.code}: {exc.message}", file=sys.stderr)
            continue
        created += out["created"]
        print(f"  {'+' if out['created'] else '='} {out['asset_ref']}")
    reg.ensure_draft("skyport-live", reset=reset_draft)
    reg.close()
    return created


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--db", default=str(ROOT / "data" / "exchange.db"))
    p.add_argument("--only", nargs="*")
    p.add_argument("--reset-draft", action="store_true")
    a = p.parse_args()
    Path(a.db).parent.mkdir(parents=True, exist_ok=True)
    n = seed(a.db, a.only, a.reset_draft)
    print(f"seeded: {n} new publications")
