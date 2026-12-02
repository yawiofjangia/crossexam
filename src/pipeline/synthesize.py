"""Synthesizer: extractive (default) + optional LLM path stub."""

from __future__ import annotations

import os
import re
from uuid import uuid4

from src.schemas.docket import EvidenceCard, RawHit


def _card_id() -> str:
    return f"ev_{uuid4().hex[:10]}"


def _summarize(snippet: str, title: str, side: str) -> str:
    text = " ".join((snippet or title).split())
    if not text:
        return f"{'Supporting' if side == 'pro' else 'Challenging'} evidence: {title}"
    # First sentence-ish
    parts = re.split(r"(?<=[.!?])\s+", text)
    first = parts[0][:220]
    prefix = "Supports" if side == "pro" else "Challenges"
    return f"{prefix}: {first}"


def extractive_cards(
    scored: list[tuple[RawHit, float]],
    *,
    side: str,
    claim_fragment: str,
) -> list[EvidenceCard]:
    cards: list[EvidenceCard] = []
    for hit, score in scored:
        snippet = " ".join(hit.snippet.split())[:360]
        cards.append(
            EvidenceCard(
                id=_card_id(),
                side=side,  # type: ignore[arg-type]
                summary=_summarize(snippet, hit.title, side),
                snippet=snippet or hit.title,
                url=hit.url,
                source=hit.source_id,
                score=round(score, 3),
                claim_fragment=claim_fragment[:160],
                confidence_local=round(min(0.9, 0.35 + score), 3),
            )
        )
    return cards


def synthesize(
    pro_scored: list[tuple[RawHit, float]],
    con_scored: list[tuple[RawHit, float]],
    *,
    claim_text: str,
) -> tuple[list[EvidenceCard], list[EvidenceCard], str]:
    """Return (pro_cards, con_cards, synthesis_mode).

    LLM is optional and never the only path. Without LLM_API_KEY we always
    use extractive snippets + templated summaries.
    """
    mode = "extractive"
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if api_key:
        try:
            cards = _try_llm(pro_scored, con_scored, claim_text=claim_text, api_key=api_key)
            if cards is not None:
                return cards[0], cards[1], "llm"
        except Exception:  # noqa: BLE001 — fall back silently
            mode = "extractive"

    pro = extractive_cards(pro_scored, side="pro", claim_fragment=claim_text)
    con = extractive_cards(con_scored, side="con", claim_fragment=claim_text)
    return pro, con, mode


def _try_llm(
    pro_scored: list[tuple[RawHit, float]],
    con_scored: list[tuple[RawHit, float]],
    *,
    claim_text: str,
    api_key: str,
) -> tuple[list[EvidenceCard], list[EvidenceCard]] | None:
    """Optional LLM synthesis behind LLM_API_KEY.

    Milestone 2 keeps the extractive path complete and production-default.
    Returning None (or raising) forces a silent extractive fallback — the
    orchestrator must never block on LLM availability.
    """
    _ = (pro_scored, con_scored, claim_text, api_key)
    return None
