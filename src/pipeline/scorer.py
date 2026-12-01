"""Score, dedupe, and diversify evidence hits."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from src.schemas.docket import RawHit

TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(TOKEN_RE.findall(text.lower()))


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def host_of(url: str) -> str:
    try:
        return urlparse(url).netloc.lower().removeprefix("www.")
    except Exception:  # noqa: BLE001
        return ""


def relevance(hit: RawHit, claim_keywords: list[str]) -> float:
    bag = _tokens(f"{hit.title} {hit.snippet}")
    kw = set(claim_keywords)
    overlap = jaccard(bag, kw)
    # Slight boost for academic / encyclopedia sources on science-ish claims
    type_boost = {
        "wikipedia": 0.05,
        "wikidata": 0.02,
        "crossref": 0.1,
        "arxiv": 0.1,
        "hackernews": 0.03,
        "reddit": 0.0,
    }.get(hit.source_id, 0.0)
    recency = 0.0
    if hit.published_at and hit.published_at[:4].isdigit():
        year = int(hit.published_at[:4])
        if year >= 2020:
            recency = 0.05
        elif year >= 2015:
            recency = 0.02
    return min(1.0, overlap + type_boost + recency)


def dedupe(hits: list[RawHit], *, title_threshold: float = 0.85) -> list[RawHit]:
    kept: list[RawHit] = []
    seen_urls: set[str] = set()
    seen_titles: list[set[str]] = []
    for hit in hits:
        url_key = hit.url.rstrip("/").lower()
        if url_key in seen_urls:
            continue
        title_toks = _tokens(hit.title)
        if any(jaccard(title_toks, prev) >= title_threshold for prev in seen_titles):
            continue
        seen_urls.add(url_key)
        seen_titles.append(title_toks)
        kept.append(hit)
    return kept


def diversify(hits: list[tuple[RawHit, float]], top_k: int = 8) -> list[tuple[RawHit, float]]:
    """Greedy diversity: prefer new hosts and source types."""
    selected: list[tuple[RawHit, float]] = []
    hosts: set[str] = set()
    sources: set[str] = set()
    remaining = sorted(hits, key=lambda x: x[1], reverse=True)
    while remaining and len(selected) < top_k:
        best_i = 0
        best_adj = -1.0
        for i, (hit, score) in enumerate(remaining):
            h = host_of(hit.url)
            adj = score
            if h in hosts:
                adj -= 0.15
            if hit.source_id in sources:
                adj -= 0.08
            if adj > best_adj:
                best_adj = adj
                best_i = i
        hit, score = remaining.pop(best_i)
        selected.append((hit, score))
        hosts.add(host_of(hit.url))
        sources.add(hit.source_id)
    return selected


def score_rail(
    hits: list[RawHit],
    claim_keywords: list[str],
    *,
    top_k: int = 8,
) -> list[tuple[RawHit, float]]:
    unique = dedupe(hits)
    scored = [(h, relevance(h, claim_keywords)) for h in unique]
    scored = [(h, s) for h, s in scored if s > 0.02 or h.source_id in {"wikipedia", "crossref", "arxiv"}]
    return diversify(scored, top_k=top_k)


def source_diversity_score(pro: list[RawHit], con: list[RawHit]) -> float:
    sources = {h.source_id for h in pro + con}
    hosts = {host_of(h.url) for h in pro + con if host_of(h.url)}
    # Normalize roughly: 5 source types + several hosts → ~1.0
    return min(1.0, (len(sources) / 5.0) * 0.6 + (min(len(hosts), 8) / 8.0) * 0.4)
