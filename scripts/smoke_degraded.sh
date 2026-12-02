#!/usr/bin/env bash
# Chaos smoke: force one adapter to fail; expect degraded (not crashed) docket.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT"

python3 - <<'PY'
import asyncio, sys
from pathlib import Path

from src.adapters import default_adapters
from src.adapters.base import BaseAdapter
from src.pipeline.orchestrator import run_pipeline

ROOT = Path.cwd()


class ForcedFailAdapter(BaseAdapter):
    source_id = "forced_fail"

    async def _fetch(self, query: str):
        raise RuntimeError("injected failure for degraded smoke")

    def _parse(self, raw, *, query: str, rail: str):
        return []


async def main():
    pool = default_adapters(
        use_fixtures=True,
        fixture_dir=str(ROOT / "fixtures" / "cached"),
        fixture_key="mrna-hospitalization",
    )
    # Replace reddit with a hard-failing adapter so at least one diag is failed
    # while the remaining fixture-backed adapters still populate both rails.
    adapters = [a for a in pool if a.source_id != "reddit"] + [ForcedFailAdapter()]
    docket = await run_pipeline(
        "mRNA vaccines reduce hospitalization from COVID-19",
        use_fixtures=True,
        fixture_dir=str(ROOT / "fixtures" / "cached"),
        fixture_key="mrna-hospitalization",
        adapters=adapters,
    )
    print(f"status={docket.status}")
    print(f"pro={len(docket.sides['pro'])} con={len(docket.sides['con'])}")
    print(
        "adapters="
        + ",".join(f"{a.source_id}:{a.status}" for a in docket.diagnostics.adapters)
    )
    if docket.status != "degraded":
        print(f"FAIL: expected degraded, got {docket.status}", file=sys.stderr)
        sys.exit(1)
    if not (docket.sides["pro"] or docket.sides["con"]):
        print("FAIL: expected usable cards on at least one rail", file=sys.stderr)
        sys.exit(1)
    if not any(a.status == "failed" for a in docket.diagnostics.adapters):
        print("FAIL: expected a failed adapter in diagnostics", file=sys.stderr)
        sys.exit(1)
    print("SMOKE DEGRADED OK")

asyncio.run(main())
PY
