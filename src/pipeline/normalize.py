"""Claim normalization: canonical text, entities, keywords, stance query hints."""

from __future__ import annotations

import hashlib
import re

from src.schemas.docket import NormalizedClaim

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "to", "of", "in", "on", "for", "and", "or", "that", "this", "with",
    "as", "by", "at", "from", "it", "its", "into", "than", "then", "will",
    "can", "could", "should", "would", "may", "might", "have", "has", "had",
    "do", "does", "did", "not", "no", "yes", "about", "over", "under",
}

ENTITY_RE = re.compile(
    r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3})\b"
    r"|\b([A-Z]{2,})\b"
)


def normalize_claim(raw: str) -> NormalizedClaim:
    text = " ".join(raw.strip().split())
    if len(text) < 8:
        raise ValueError("Claim too short — paste a full factual claim (e.g. 'mRNA vaccines reduce hospitalization').")
    if len(text) > 500:
        raise ValueError("Claim too long — keep it under 500 characters.")

    lowered = text.lower().rstrip(".!?")
    tokens = re.findall(r"[a-z0-9]+", lowered)
    keywords = [t for t in tokens if t not in STOPWORDS and len(t) > 2]
    # Prefer distinctive terms
    keywords = list(dict.fromkeys(keywords))[:12]

    entities: list[str] = []
    for m in ENTITY_RE.finditer(text):
        ent = m.group(0)
        if ent.lower() not in STOPWORDS and len(ent) > 1:
            entities.append(ent)
    entities = list(dict.fromkeys(entities))[:8]

    time_hints = [m.group(0) for m in re.finditer(r"\b(?:19|20)\d{2}\b", text)]

    claim_id = "claim_" + hashlib.sha1(lowered.encode()).hexdigest()[:10]

    core = " ".join(keywords[:6]) or lowered
    stance_hints = {
        "pro": [
            f"evidence supporting {lowered}",
            f"{core} benefits effectiveness",
            f"{core} confirmed proven",
        ],
        "con": [
            f"criticism of {lowered}",
            f"{core} limitations risks refuted",
            f"{core} controversy disputed",
        ],
    }

    return NormalizedClaim(
        claim_id=claim_id,
        raw=raw.strip(),
        canonical_text=text,
        entities=entities,
        keywords=keywords,
        time_hints=time_hints,
        stance_hints=stance_hints,
    )
