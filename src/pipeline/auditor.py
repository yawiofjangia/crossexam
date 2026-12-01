"""Auditor: contradictions, coverage gaps, confidence band."""

from __future__ import annotations

import re

from src.pipeline.scorer import host_of, jaccard, _tokens
from src.schemas.docket import Confidence, Contradiction, EvidenceCard


NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")


def audit(
    pro: list[EvidenceCard],
    con: list[EvidenceCard],
    *,
    claim_keywords: list[str],
    adapter_statuses: list[str],
) -> tuple[list[Contradiction], list[str], Confidence, int]:
    contradictions: list[Contradiction] = []
    gaps: list[str] = []

    pro_urls = {c.url.rstrip("/").lower(): c for c in pro}
    con_urls = {c.url.rstrip("/").lower(): c for c in con}
    overlap_urls = set(pro_urls) & set(con_urls)
    for url in overlap_urls:
        contradictions.append(
            Contradiction(
                pro_id=pro_urls[url].id,
                con_id=con_urls[url].id,
                note=f"Same URL cited on both rails: {url}",
            )
        )

    # Opposing numbers/dates between top cards
    for pc in pro[:4]:
        p_nums = set(NUMBER_RE.findall(pc.snippet))
        if not p_nums:
            continue
        for cc in con[:4]:
            c_nums = set(NUMBER_RE.findall(cc.snippet))
            if p_nums and c_nums and p_nums != c_nums and p_nums & c_nums == set():
                # Different numbers appearing in opposing snippets
                contradictions.append(
                    Contradiction(
                        pro_id=pc.id,
                        con_id=cc.id,
                        note=f"Conflicting figures across rails ({', '.join(sorted(p_nums)[:3])} vs {', '.join(sorted(c_nums)[:3])})",
                    )
                )
                break

    # Soft semantic opposition: high lexical overlap but opposite rails
    for pc in pro[:5]:
        pt = _tokens(pc.snippet)
        for cc in con[:5]:
            if jaccard(pt, _tokens(cc.snippet)) >= 0.35 and pc.url != cc.url:
                contradictions.append(
                    Contradiction(
                        pro_id=pc.id,
                        con_id=cc.id,
                        note="Overlapping language on opposite rails — check context carefully",
                    )
                )
                if len(contradictions) >= 6:
                    break
        if len(contradictions) >= 6:
            break

    # Deduplicate contradiction notes roughly
    seen: set[tuple[str, str]] = set()
    uniq: list[Contradiction] = []
    for c in contradictions:
        key = (c.pro_id, c.con_id)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(c)
    contradictions = uniq[:8]

    academic = {"crossref", "arxiv"}
    all_sources = {c.source for c in pro + con}
    if not (all_sources & academic):
        sci_hint = any(k in {"vaccine", "climate", "quantum", "mrna", "protein", "genome", "carbon"} for k in claim_keywords)
        if sci_hint:
            gaps.append("no peer-reviewed source (CrossRef/arXiv) retrieved")
    if "wikipedia" not in all_sources and "wikidata" not in all_sources:
        gaps.append("no encyclopedia grounding (Wikipedia/Wikidata)")
    if not pro:
        gaps.append("prosecutor rail empty — supporting evidence missing")
    if not con:
        gaps.append("defense rail empty — challenging evidence missing")
    if len({host_of(c.url) for c in pro + con}) < 3:
        gaps.append("low host diversity across citations")
    if adapter_statuses.count("ok") < 2:
        gaps.append("fewer than two source adapters succeeded")

    # Confidence
    both_sides = bool(pro) and bool(con)
    n_cards = len(pro) + len(con)
    n_ok = adapter_statuses.count("ok")
    if both_sides and n_cards >= 6 and n_ok >= 3 and len(gaps) <= 1:
        band = "high"
        rationale = "Both rails populated from multiple adapters with limited gaps."
    elif both_sides and n_cards >= 3 and n_ok >= 2:
        band = "medium"
        rationale = "Both rails have usable cards; some coverage or adapter gaps remain."
    else:
        band = "low"
        rationale = "Sparse coverage, single-rail results, or widespread adapter failures."
        if not both_sides:
            # Cap already low
            pass

    return contradictions, gaps, Confidence(band=band, rationale=rationale), len(overlap_urls)
