# CrossExam — Architecture

Winning concept from CONCEPTS.md. Design only; no application code in this prep.

## 1. Goal & non-goals

**Goal:** Given a natural-language claim, produce a durable **Evidence Docket**: normalized claim, pro/con evidence cards with citations, contradiction notes, coverage gaps, confidence band, and export (JSON + Markdown).

**Non-goals:** Open-ended chat; paid APIs; on-chain payments; fine-tuned models; user accounts (v1 uses anonymous session + optional shareable docket id).

## 2. Component map

```
┌─────────────────────────────────────────────────────────────┐
│  Web UI (static)                                            │
│  claim form · progress rails · docket view · export buttons │
└────────────────────────────┬────────────────────────────────┘
                             │ HTTPS JSON
┌────────────────────────────▼────────────────────────────────┐
│  API Gateway (FastAPI or Express)                           │
│  POST /api/dockets  GET /api/dockets/:id  GET /health       │
│  validate · job id · SSE or poll for progress               │
└──────┬──────────────┬───────────────────────────┬───────────┘
       │              │                           │
┌──────▼──────┐ ┌─────▼──────────┐ ┌──────────────▼──────────┐
│ Normalizer  │ │ Orchestrator   │ │ Docket Store            │
│ claim parse │ │ dual-rail jobs │ │ memory + JSON files     │
│ stance hints│ │ timeouts       │ │ (Render disk ephemeral; │
│ keywords    │ │ merge          │ │  fixtures for demo)     │
└─────────────┘ └─────┬──────────┘ └─────────────────────────┘
                      │
        ┌─────────────┴─────────────┐
        │                           │
┌───────▼────────┐         ┌────────▼────────┐
│ PRO Gatherer   │         │ CON Gatherer    │
│ query variants │         │ query variants  │
│ support bias   │         │ refute bias     │
└───────┬────────┘         └────────┬────────┘
        │                           │
        └─────────────┬─────────────┘
                      │
              ┌───────▼────────┐
              │ Source Adapters│  (shared pool, rate-limited)
              │ wiki · crossref· arxiv · hn · reddit · ddg*
              └───────┬────────┘
                      │
              ┌───────▼────────┐
              │ Scorer         │  relevance, diversity, recency
              ├────────────────┤
              │ Synthesizer    │  LLM optional + extractive fallback
              ├────────────────┤
              │ Auditor        │  contradictions · coverage gaps
              └────────────────┘
```

\* DuckDuckGo HTML lite only as last-resort discoverer; prefer structured APIs.

## 3. Data flow (happy path)

1. **UI** posts `{ claim, locale? }` → API returns `{ docketId }` immediately.
2. **Normalizer** produces `{ claim_id, canonical_text, entities[], keywords[], time_hints[] }`.
3. **Orchestrator** fans out:
   - PRO queries: `"evidence supporting …"`, entity + affirmative keywords.
   - CON queries: `"criticism"`, `"refuted"`, `"limits"`, negations / rival entities.
4. Each **adapter** returns raw hits `{ url, title, snippet, published_at?, source_id }` under a per-adapter budget (N results, T ms).
5. **Scorer** dedupes by URL/title similarity, scores relevance to claim, source diversity (host + type), and recency; keeps top-K per rail.
6. **Synthesizer** builds evidence cards `{ side, claim_fragment, quote_or_snippet, citation, confidence_local }`.  
   - If free LLM available: short structured JSON completion with strict schema.  
   - Else: extractive cards from snippets + template paragraphs.
7. **Auditor** flags:
   - same-URL used on both sides;
   - opposing numbers/dates;
   - missing source classes (e.g. no primary/academic when claim is scientific).
8. **Store** writes docket JSON; UI polls / SSE until `status=ready|degraded|failed`.
9. **Export:** `GET …/markdown` and download JSON for the Devpost “additional file” sample packs.

## 4. Model & tool integration

| Layer | Choice | Notes |
|-------|--------|-------|
| Runtime | Python 3.12 + FastAPI **or** Node 20 + Express | Prefer Python if adapters are request/BeautifulSoup heavy; either is fine if modular. |
| LLM (optional) | Groq free or Gemini free tier | Env `LLM_API_KEY`; if missing/429 → extractive path. Never block pipeline. |
| Embeddings | None required for v1 | Lexical overlap + simple token Jaccard for dedupe/relevance. |
| Sources | Wikipedia REST, Wikidata wbsearch, CrossRef works, arXiv Atom/API, HN Algolia, Reddit `.json` | All free/public; User-Agent set; cache responses 10–30 min in-memory. |
| Frontend | Vanilla or lightweight Vite/React static | One composition: claim → dual rails → docket. No dashboard clutter. |

**Orchestration pattern:** Explicit state machine `queued → gathering → scoring → synthesizing → auditing → ready`, with `degraded` if ≥1 rail has usable cards and some adapters failed.

## 5. Failure & rate-limit handling

| Failure | Behavior |
|---------|----------|
| Adapter timeout | Soft-fail that adapter; continue with others; record in `diagnostics.adapters[]`. |
| HTTP 429 / 503 | Exponential backoff once (e.g. 500ms → 2s); then skip; circuit-open that adapter for the job. |
| All adapters fail | `status=failed` with human message + suggest canned demo claim. |
| LLM 429 / schema fail | Fall back to extractive synthesizer; set `synthesis_mode=extractive`. |
| Partial rail empty | Still emit docket; Auditor marks `coverage.gaps` loudly; confidence capped to `low`. |
| Malformed claim | 400 with examples; do not start job. |
| Store loss (free dyno restart) | Accept ephemeral store; ship 3–5 **fixture dockets** baked into repo for live demo reliability. |

**Budgets (per job, tunable):** wall clock ≤ 45s; ≤ 12 adapter calls; ≤ 8 cards/side; concurrency ≤ 4 outbound requests.

**Observability:** structured log line per stage; `/health` reports adapter circuit state and LLM mode.

## 6. Security & trust

- No user secrets in v1; no vault.
- Sanitize outbound URLs; block `file:` / private IPs if any fetch-of-page is added later (v1 prefers API snippets over scraping full pages).
- Cite sources with absolute URLs; never invent citations (synthesizer prompt + extractive path only use retrieved hits).
- Rate-limit API by IP (simple in-memory token bucket) to protect free dyno.

## 7. Deployment plan

| Piece | Target | Why |
|-------|--------|-----|
| API + optional SSR | **Render free** Web Service | Live URL for Devpost; cold starts OK if fixtures + video cover. |
| Static UI | Same service `GET /` **or** GitHub Pages → API CORS | Prefer single URL for judges. |
| Repo | Public GitHub | Required; MIT or Apache-2.0; disclose third-party libs. |
| Secrets | Render env only | Optional `LLM_API_KEY`; app runs without it. |
| Backup demo | Recorded walkthrough + local `docker compose` / `uvicorn` in README | If free dyno sleeps, video + fixtures still show product. |

**Deploy sequence:** push main → Render auto-deploy → hit `/health` → run one live claim → freeze 3 fixture dockets used in video.

## 8. Repo layout (target)

```
zyrelyx/                 # or cross-exam/ public repo root
├── README.md            # problem, architecture sketch, runbook, disclosures
├── LICENSE
├── pyproject.toml       # or package.json
├── .env.example         # LLM_API_KEY optional
├── docs/
│   ├── ARCHITECTURE.md  # copy or link from prep
│   └── DEMO-SCRIPT.md
├── src/
│   ├── api/             # routes, health, rate limit
│   ├── pipeline/
│   │   ├── normalize.py
│   │   ├── orchestrator.py
│   │   ├── scorer.py
│   │   ├── synthesize.py
│   │   └── auditor.py
│   ├── adapters/
│   │   ├── base.py
│   │   ├── wikipedia.py
│   │   ├── crossref.py
│   │   ├── arxiv.py
│   │   ├── hackernews.py
│   │   └── reddit.py
│   ├── store/
│   └── schemas/         # Docket, EvidenceCard, Diagnostics
├── web/                 # static UI
├── fixtures/            # canned dockets for demo + tests
├── tests/
│   ├── unit/
│   └── golden/          # claim → docket shape snapshots
└── scripts/
    ├── smoke_live.sh
    └── export_sample_pack.sh  # zip ≤35MB for Devpost upload
```

## 9. Docket schema (contract)

```json
{
  "id": "dock_…",
  "status": "ready|degraded|failed",
  "claim": { "raw": "…", "canonical": "…" },
  "sides": {
    "pro": [{ "summary": "…", "snippet": "…", "url": "…", "source": "wikipedia", "score": 0.0 }],
    "con": [{ "…": "…" }]
  },
  "contradictions": [{ "pro_id": "…", "con_id": "…", "note": "…" }],
  "gaps": ["no peer-reviewed source", "…"],
  "confidence": { "band": "low|medium|high", "rationale": "…" },
  "synthesis_mode": "llm|extractive",
  "diagnostics": { "adapters": [], "elapsed_ms": 0 },
  "created_at": "ISO-8601"
}
```

## 10. Rubric → architecture mapping

| Rubric | How this design earns it |
|--------|---------------------------|
| Architecture 35% | Modular adapters, explicit orchestrator, failure modes, schema contract, tests + fixtures. |
| Innovation 25% | Dual-rail adversarial gather + auditor; docket as artifact. |
| Utility 25% | Replaces hours of one-sided tab-spelunking; export for real workflows. |
| Demo 15% | Single live URL, fixture claims, progress UI, Markdown export visible on camera. |
