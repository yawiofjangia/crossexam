#!/usr/bin/env python3
"""Bake full docket JSON for each offline fixture claim."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.pipeline.orchestrator import run_pipeline  # noqa: E402


async def bake_one(claim_id: str, claim: str) -> None:
    docket = await run_pipeline(
        claim,
        use_fixtures=True,
        fixture_dir=str(ROOT / "fixtures" / "cached"),
        fixture_key=claim_id,
    )
    out = ROOT / "fixtures" / "dockets" / f"{claim_id}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    # Stable id for fixtures
    data = docket.model_dump()
    data["id"] = f"dock_fixture_{claim_id.replace('-', '_')}"
    out.write_text(json.dumps(data, indent=2), encoding="utf-8")
    md = ROOT / "fixtures" / "dockets" / f"{claim_id}.md"
    docket.id = data["id"]
    md.write_text(docket.to_markdown(), encoding="utf-8")
    print(f"baked {out} status={docket.status}")


async def main() -> None:
    catalog = json.loads((ROOT / "fixtures" / "claims.json").read_text(encoding="utf-8"))
    for item in catalog:
        await bake_one(item["id"], item["claim"])


if __name__ == "__main__":
    asyncio.run(main())
