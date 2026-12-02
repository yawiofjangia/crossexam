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
