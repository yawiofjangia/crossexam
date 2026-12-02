# CrossExam

**Two-sided evidence dockets for any claim — prosecutor, defense, and the gaps between them.**

Paste a factual claim. CrossExam fans out **dual-rail** source gatherers (support vs challenge), scores and dedupes hits, then emits a durable **Evidence Docket** (JSON + Markdown) with citations, contradiction notes, coverage gaps, and a confidence band. This is a workflow artifact for diligence and fact packs — not a chat UI.

Built for the Zyrelyx Global AI Hackathon (Dec 1–7, 2026): free/public APIs only; optional LLM never required.

## For judges — 60-second tour

1. Open **https://crossexam.onrender.com** (Render free; first hit may cold-start ~30–60s).
2. Click **Prefill demo claim** → **Build docket** (or expand Offline fixtures and click a canned claim for a faster, offline-safe run).
3. Watch the **Prosecutor** and **Defense** rails gather in parallel, then open the docket.
4. Look for: two rails with citations, **confidence** band, **contradictions**, **gaps**, and collapsed **diagnostics** (adapter ok/failed/timeout).
5. Export Markdown / JSON from the docket footer.

Local (same path as the live service):

```bash
pip install -e ".[dev]"
uvicorn src.api.app:app --host 0.0.0.0 --port 8000
# open http://127.0.0.1:8000
```

Repo: https://github.com/yawiofjangia/crossexam · Sample dockets: `sample-pack/` (or `bash scripts/build_sample_pack.sh` → `dist/crossexam-sample-pack.zip`).

## Architecture (short)

```
claim → Normalizer → Orchestrator (PRO ∥ CON)
                         ↓
              Source adapters (timeout + circuit breaker)
                         ↓
              Scorer → Extractive synthesizer → Auditor → Docket store
```

- **Adapters:** Wikipedia/Wikidata, CrossRef, arXiv, Hacker News Algolia, Reddit public JSON
- **Default synthesis:** extractive snippets + templates (`synthesis_mode=extractive`)
- **Optional LLM:** set `LLM_API_KEY` later; missing/failing keys fall back automatically
- **Failure model:** per-adapter soft-fail; docket may be `ready`, `degraded`, or `failed`

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full design.

## Quick start

```bash
cd repo
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# tests
pytest -q

# offline end-to-end smoke (fixture claim → docket file)
bash scripts/smoke_live.sh

# chaos smoke: one adapter forced to fail → degraded (not crash)
bash scripts/smoke_degraded.sh

# API + UI (same start command as render.yaml)
uvicorn src.api.app:app --host 0.0.0.0 --port 8000
# open http://127.0.0.1:8000
```

First viewport: brand, claim box, **Build docket**, and **Prefill demo claim**. Offline fixtures live in a collapsed section and run the real pipeline against cached adapter payloads under `fixtures/cached/` (no API keys, no network).

### Deploy (Render free)

`render.yaml` is ready. A human must still: create a Render account → connect the public GitHub repo → create the Web Service (or apply the blueprint) → confirm `/health`. Do not require `LLM_API_KEY`.

### Useful endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health` | Liveness |
| GET | `/api/fixtures` | Canned claims |
| POST | `/api/dockets` | `{ "claim": "…", "fixture": "mrna-hospitalization"? }` |
| GET | `/api/dockets/:id` | Poll docket JSON |
| GET | `/api/dockets/:id/markdown` | Markdown export |

## Third-party disclosure

| Component | Role | License / access |
|-----------|------|------------------|
| [FastAPI](https://fastapi.tiangolo.com/) | HTTP API | MIT |
| [Uvicorn](https://www.uvicorn.org/) | ASGI server | BSD-3-Clause |
| [httpx](https://www.python-httpx.org/) | Async HTTP client | BSD-3-Clause |
| [Pydantic](https://docs.pydantic.dev/) | Schema validation | MIT |
| [pytest](https://pytest.org/) / [respx](https://lundberg.github.io/respx/) | Tests | MIT |
| Wikipedia REST / MediaWiki API | Source adapter | Free public API; attribution via citations |
| Wikidata `wbsearchentities` | Entity grounding | Free public API |
| [CrossRef](https://api.crossref.org/) Works API | Scholarly metadata | Free polite pool |
| [arXiv](https://arxiv.org/help/api) API | Preprint search | Free public API |
| [HN Algolia](https://hn.algolia.com/api) | Discussion search | Free public API |
| Reddit `.json` search | Optional discussion search | Public JSON endpoints |

No paid search or paid LLM is required for the demo path. Design ideas only were informed by prior evidence-packing workflows; all application code in this repo is written fresh for this sprint.

## License

MIT — see [LICENSE](LICENSE).
