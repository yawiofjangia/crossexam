#!/usr/bin/env bash
# End-to-end smoke: offline fixture pipeline → valid docket JSON (+ markdown).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export PYTHONPATH="$ROOT"
OUT_DIR="${ROOT}/dockets"
mkdir -p "$OUT_DIR"
OUT_JSON="${OUT_DIR}/smoke_mrna-hospitalization.json"
OUT_MD="${OUT_DIR}/smoke_mrna-hospitalization.md"

python3 - <<'PY'
import asyncio, json, sys
from pathlib import Path

from src.pipeline.orchestrator import run_pipeline

ROOT = Path(__file__).resolve().parent if False else Path.cwd()
# script runs with cwd=ROOT

async def main():
    docket = await run_pipeline(
        "mRNA vaccines reduce hospitalization from COVID-19",
        use_fixtures=True,
        fixture_dir=str(ROOT / "fixtures" / "cached"),
        fixture_key="mrna-hospitalization",
    )
    out_json = ROOT / "dockets" / "smoke_mrna-hospitalization.json"
    out_md = ROOT / "dockets" / "smoke_mrna-hospitalization.md"
    out_json.write_text(json.dumps(docket.model_dump(), indent=2), encoding="utf-8")
    out_md.write_text(docket.to_markdown(), encoding="utf-8")
    print(f"status={docket.status}")
    print(f"pro={len(docket.sides['pro'])} con={len(docket.sides['con'])}")
    print(f"synthesis_mode={docket.synthesis_mode}")
    print(f"wrote {out_json}")
    print(f"wrote {out_md}")
    if docket.status not in {"ready", "degraded"}:
        print("FAIL: expected ready|degraded", file=sys.stderr)
        sys.exit(1)
    if not docket.sides["pro"] or not docket.sides["con"]:
        print("FAIL: both rails must be non-empty", file=sys.stderr)
        sys.exit(1)
    for side in ("pro", "con"):
        for card in docket.sides[side]:
            if not card.url.startswith("http"):
                print(f"FAIL: bad url {card.url}", file=sys.stderr)
                sys.exit(1)
    print("SMOKE OK")

asyncio.run(main())
PY
