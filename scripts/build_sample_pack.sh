#!/usr/bin/env bash
# Regenerate sample-pack/ and zip to dist/crossexam-sample-pack.zip (< 35 MB).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PACK="${ROOT}/sample-pack"
DIST="${ROOT}/dist"
ZIP="${DIST}/crossexam-sample-pack.zip"
DOCKETS="${PACK}/dockets"

export PYTHONPATH="$ROOT"
mkdir -p "$DOCKETS" "$DIST"

echo "==> copy baked fixture dockets"
cp -f fixtures/dockets/mrna-hospitalization.json "$DOCKETS/"
cp -f fixtures/dockets/mrna-hospitalization.md "$DOCKETS/"
cp -f fixtures/dockets/climate-human-cause.json "$DOCKETS/"
cp -f fixtures/dockets/climate-human-cause.md "$DOCKETS/"

echo "==> copy ARCHITECTURE.md"
cp -f docs/ARCHITECTURE.md "$PACK/ARCHITECTURE.md"

echo "==> capture local-pipeline live-run docket"
python3 - <<'PY'
import asyncio, json, sys
from pathlib import Path

from src.pipeline.orchestrator import run_pipeline

ROOT = Path.cwd()
out_dir = ROOT / "sample-pack" / "dockets"
claim = "mRNA vaccines reduce hospitalization from COVID-19"

async def main():
    # Prefer a real network run; fall back to fixture cache so the pack always builds.
    try:
        docket = await asyncio.wait_for(
            run_pipeline(claim, use_fixtures=False),
            timeout=50,
        )
        label = "live-run-local"
        if docket.status not in {"ready", "degraded"} or not docket.sides["pro"] or not docket.sides["con"]:
            raise RuntimeError(f"live incomplete: status={docket.status}")
        print(f"live-run path=network status={docket.status}")
    except Exception as exc:
        print(f"live network unavailable ({exc!r}); using fixture pipeline", file=sys.stderr)
        docket = await run_pipeline(
            claim,
            use_fixtures=True,
            fixture_dir=str(ROOT / "fixtures" / "cached"),
            fixture_key="mrna-hospitalization",
        )
        label = "live-run-local"
        print(f"live-run path=fixture status={docket.status}")

    (out_dir / f"{label}.json").write_text(
        json.dumps(docket.model_dump(), indent=2), encoding="utf-8"
    )
    (out_dir / f"{label}.md").write_text(docket.to_markdown(), encoding="utf-8")
    print(f"wrote {label}.json / {label}.md")

asyncio.run(main())
PY

echo "==> write sample-pack README"
cat > "$PACK/README.md" <<'EOF'
# CrossExam — sample pack

Submission additional file for the Zyrelyx Global AI Hackathon: example **Evidence Dockets** produced by CrossExam, plus the architecture note.

## Contents

| Path | What it is |
|------|------------|
| `dockets/mrna-hospitalization.{json,md}` | Baked fixture docket (offline demo claim) |
| `dockets/climate-human-cause.{json,md}` | Baked fixture docket (second offline claim) |
| `dockets/live-run-local.{json,md}` | Captured from the local dual-rail pipeline (network when available; else fixture cache) |
| `ARCHITECTURE.md` | System design (adapters, failure model, schema) |

## How to reproduce

From the repo root (Python 3.12+):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
bash scripts/bake_fixtures.py          # refresh fixtures/dockets/
bash scripts/build_sample_pack.sh      # regenerates this folder + dist zip
```

Live product: https://crossexam.onrender.com  
Source: https://github.com/yawiofjangia/crossexam

Offline smoke without this pack: `bash scripts/smoke_live.sh`

## What to look for in a docket

- Dual rails: `sides.pro` / `sides.con` with citations (`url`, `source`, `snippet`)
- Confidence band + rationale
- `contradictions` and `gaps` from the auditor
- `diagnostics.adapters[]` (ok / failed / timeout / circuit_open)
- `synthesis_mode` (default `extractive`; LLM optional)
EOF

echo "==> zip"
rm -f "$ZIP"
# Store relative paths from repo root so unzip layout is sample-pack/...
(
  cd "$ROOT"
  zip -r -q "$ZIP" sample-pack \
    -x "sample-pack/.DS_Store" \
    -x "sample-pack/**/.DS_Store"
)

BYTES=$(wc -c < "$ZIP" | tr -d ' ')
MB=$(python3 -c "print(f'{${BYTES}/1024/1024:.2f}')")
echo "zip=$ZIP bytes=$BYTES (~${MB} MB)"
python3 - <<PY
bytes = $BYTES
limit = 35 * 1024 * 1024
if bytes >= limit:
    raise SystemExit(f"FAIL: zip {bytes} bytes >= 35 MB limit")
print("SAMPLE PACK OK")
PY
