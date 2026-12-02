"""Dual-rail orchestrator: normalize → gather → score → synthesize → audit."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from src.adapters import default_adapters
from src.adapters.base import AdapterResult, BaseAdapter, CircuitBreaker
from src.pipeline.auditor import audit
from src.pipeline.normalize import normalize_claim
from src.pipeline.scorer import score_rail, source_diversity_score
from src.pipeline.synthesize import synthesize
from src.schemas.docket import (
    AdapterDiag,
    ClaimInfo,
    Diagnostics,
    Docket,
    RawHit,
    new_docket_id,
)

logger = logging.getLogger(__name__)

WALL_BUDGET_MS = 45_000
MAX_ADAPTER_CALLS = 12
CONCURRENCY = 4

ProgressCb = Callable[[Docket], Awaitable[None] | None]


async def _maybe_await(cb: ProgressCb | None, docket: Docket) -> None:
    if cb is None:
        return
    result = cb(docket)
    if asyncio.iscoroutine(result):
        await result


async def run_pipeline(
    raw_claim: str,
    *,
    docket_id: str | None = None,
    use_fixtures: bool = False,
    fixture_dir: str | None = None,
    fixture_key: str | None = None,
    adapters: list[BaseAdapter] | None = None,
    on_progress: ProgressCb | None = None,
) -> Docket:
    t0 = time.perf_counter()
    normalized = normalize_claim(raw_claim)
    docket = Docket(
        id=docket_id or new_docket_id(),
        status="queued",
        claim=ClaimInfo(raw=normalized.raw, canonical=normalized.canonical_text),
        diagnostics=Diagnostics(stage="queued", wall_budget_ms=WALL_BUDGET_MS),
    )

    async def bump(stage: str, status: str | None = None) -> None:
        docket.diagnostics.stage = stage
        if status:
            docket.status = status  # type: ignore[assignment]
        else:
            docket.status = stage if stage in {
                "queued", "gathering", "scoring", "synthesizing", "auditing"
            } else docket.status
        docket.diagnostics.elapsed_ms = int((time.perf_counter() - t0) * 1000)
        await _maybe_await(on_progress, docket)

    await bump("gathering")

    pool = adapters or default_adapters(
        use_fixtures=use_fixtures,
        fixture_dir=fixture_dir,
        fixture_key=fixture_key,
    )
    # Fresh circuit per job
    for a in pool:
        a.circuit = CircuitBreaker()
        if fixture_key:
            a.fixture_key = fixture_key

    pro_queries = normalized.stance_hints.get("pro", [normalized.canonical_text])[:2]
    con_queries = normalized.stance_hints.get("con", [normalized.canonical_text])[:2]

    # Prefer primary query × all adapters per rail, then secondary if budget remains.
    tasks_spec: list[tuple[BaseAdapter, str, str]] = []
    for rail, queries in (("pro", pro_queries), ("con", con_queries)):
        primary = queries[0] if queries else normalized.canonical_text
        for adapter in pool:
            if len(tasks_spec) >= MAX_ADAPTER_CALLS:
                break
            tasks_spec.append((adapter, primary, rail))
    if len(tasks_spec) < MAX_ADAPTER_CALLS:
        for rail, queries in (("pro", pro_queries), ("con", con_queries)):
            if len(queries) < 2:
                continue
            for adapter in pool[:2]:
                if len(tasks_spec) >= MAX_ADAPTER_CALLS:
                    break
                tasks_spec.append((adapter, queries[1], rail))

    sem = asyncio.Semaphore(CONCURRENCY)
    results: list[AdapterResult] = []

    async def run_one(adapter: BaseAdapter, query: str, rail: str) -> AdapterResult:
        async with sem:
            remaining = WALL_BUDGET_MS - int((time.perf_counter() - t0) * 1000)
            if remaining < 500:
                return AdapterResult(
                    diag=AdapterDiag(
                        source_id=adapter.source_id,
                        status="skipped",
                        detail="wall-clock budget exhausted",
                    )
                )
            return await adapter.search(query, rail=rail)

    gathered = await asyncio.gather(
        *[run_one(a, q, r) for a, q, r in tasks_spec],
        return_exceptions=True,
    )

    diags: list[AdapterDiag] = []
    pro_hits: list[RawHit] = []
    con_hits: list[RawHit] = []
    for item in gathered:
        if isinstance(item, Exception):
            diags.append(
                AdapterDiag(source_id="unknown", status="failed", detail=str(item)[:200])
            )
            continue
        results.append(item)
        if item.diag:
            diags.append(item.diag)
        for hit in item.hits:
            if hit.rail == "pro":
                pro_hits.append(hit)
            elif hit.rail == "con":
                con_hits.append(hit)
            else:
                pro_hits.append(hit)

    # Aggregate per-source status (prefer ok if any call ok)
    by_source: dict[str, AdapterDiag] = {}
    for d in diags:
        prev = by_source.get(d.source_id)
        if prev is None or (d.status == "ok" and prev.status != "ok"):
            by_source[d.source_id] = d
        elif prev and d.status == "ok" and prev.status == "ok":
            prev.hits += d.hits
            prev.elapsed_ms += d.elapsed_ms

    docket.diagnostics.adapters = list(by_source.values())
    await bump("scoring")

    pro_scored = score_rail(pro_hits, normalized.keywords, top_k=8)
    con_scored = score_rail(con_hits, normalized.keywords, top_k=8)
    docket.source_diversity = round(
        source_diversity_score([h for h, _ in pro_scored], [h for h, _ in con_scored]),
        3,
    )

    await bump("synthesizing")
    pro_cards, con_cards, mode = synthesize(
        pro_scored, con_scored, claim_text=normalized.canonical_text
    )
    docket.sides = {"pro": pro_cards, "con": con_cards}
    docket.synthesis_mode = mode  # type: ignore[assignment]

    await bump("auditing")
    statuses = [d.status for d in docket.diagnostics.adapters]
    contradictions, gaps, confidence, overlap = audit(
        pro_cards,
        con_cards,
        claim_keywords=normalized.keywords,
        adapter_statuses=statuses,
    )
    docket.contradictions = contradictions
    docket.gaps = gaps
    docket.confidence = confidence
    docket.both_sides_overlap = overlap

    elapsed = int((time.perf_counter() - t0) * 1000)
    docket.diagnostics.elapsed_ms = elapsed
    docket.diagnostics.stage = "done"

    any_cards = bool(pro_cards or con_cards)
    any_adapter_issue = any(s != "ok" for s in statuses) if statuses else True
    all_failed = all(s != "ok" for s in statuses) if statuses else True
    if not any_cards and all_failed:
        docket.status = "failed"
        docket.message = (
            "All source adapters failed. Try a fixture claim, or retry when upstream APIs recover."
        )
    elif any_cards and (any_adapter_issue or not pro_cards or not con_cards):
        # Architecture: degraded when usable cards exist but some adapters failed
        # or a rail stayed empty.
        docket.status = "degraded"
        docket.message = "Docket produced with partial sources or coverage gaps."
    elif any_cards:
        docket.status = "ready"
        docket.message = None
    else:
        docket.status = "failed"
        docket.message = "No evidence cards could be assembled for this claim."

    await _maybe_await(on_progress, docket)
    logger.info(
        "pipeline done id=%s status=%s elapsed_ms=%s pro=%s con=%s",
        docket.id,
        docket.status,
        elapsed,
        len(pro_cards),
        len(con_cards),
    )
    return docket
