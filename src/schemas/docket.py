"""Docket schema contract (ARCHITECTURE.md §9)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


def new_docket_id() -> str:
    return f"dock_{uuid4().hex[:12]}"


class NormalizedClaim(BaseModel):
    claim_id: str
    raw: str
    canonical_text: str
    entities: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    time_hints: list[str] = Field(default_factory=list)
    stance_hints: dict[str, list[str]] = Field(default_factory=dict)


class RawHit(BaseModel):
    url: str
    title: str
    snippet: str
    published_at: str | None = None
    source_id: str
    rail: Literal["pro", "con", "neutral"] = "neutral"
    query: str = ""


class EvidenceCard(BaseModel):
    id: str
    side: Literal["pro", "con"]
    summary: str
    snippet: str
    url: str
    source: str
    score: float = 0.0
    claim_fragment: str = ""
    confidence_local: float = 0.5


class Contradiction(BaseModel):
    pro_id: str
    con_id: str
    note: str


class Confidence(BaseModel):
    band: Literal["low", "medium", "high"]
    rationale: str


class AdapterDiag(BaseModel):
    source_id: str
    status: Literal["ok", "timeout", "failed", "error", "circuit_open", "skipped"]
    elapsed_ms: int = 0
    hits: int = 0
    detail: str = ""


class Diagnostics(BaseModel):
    adapters: list[AdapterDiag] = Field(default_factory=list)
    elapsed_ms: int = 0
    stage: str = "queued"
    wall_budget_ms: int = 45_000


class ClaimInfo(BaseModel):
    raw: str
    canonical: str


class Docket(BaseModel):
    id: str = Field(default_factory=new_docket_id)
    status: Literal["queued", "gathering", "scoring", "synthesizing", "auditing", "ready", "degraded", "failed"] = "queued"
    claim: ClaimInfo
    sides: dict[str, list[EvidenceCard]] = Field(
        default_factory=lambda: {"pro": [], "con": []}
    )
    contradictions: list[Contradiction] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    confidence: Confidence = Field(
        default_factory=lambda: Confidence(band="low", rationale="pending")
    )
    synthesis_mode: Literal["llm", "extractive"] = "extractive"
    diagnostics: Diagnostics = Field(default_factory=Diagnostics)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    source_diversity: float = 0.0
    both_sides_overlap: int = 0
    message: str | None = None

    def to_markdown(self) -> str:
        lines = [
            f"# Evidence Docket — {self.id}",
            "",
            f"**Status:** {self.status}  ",
            f"**Claim:** {self.claim.canonical}  ",
            f"**Confidence:** {self.confidence.band} — {self.confidence.rationale}  ",
            f"**Synthesis:** {self.synthesis_mode}  ",
            f"**Source diversity:** {self.source_diversity:.2f}  ",
            f"**Both-sides URL overlap:** {self.both_sides_overlap}",
            "",
            "## Prosecutor (PRO)",
            "",
        ]
        for card in self.sides.get("pro", []):
            lines.append(f"- **{card.summary}**")
            lines.append(f"  > {card.snippet}")
            lines.append(f"  — [{card.source}]({card.url}) (score {card.score:.2f})")
            lines.append("")
        lines += ["## Defense (CON)", ""]
        for card in self.sides.get("con", []):
            lines.append(f"- **{card.summary}**")
            lines.append(f"  > {card.snippet}")
            lines.append(f"  — [{card.source}]({card.url}) (score {card.score:.2f})")
            lines.append("")
        if self.contradictions:
            lines += ["## Contradictions", ""]
            for c in self.contradictions:
                lines.append(f"- {c.note} (`{c.pro_id}` ↔ `{c.con_id}`)")
            lines.append("")
        if self.gaps:
            lines += ["## Open questions / gaps", ""]
            for g in self.gaps:
                lines.append(f"- {g}")
            lines.append("")
        lines += [
            "## Diagnostics",
            "",
            f"Elapsed: {self.diagnostics.elapsed_ms} ms",
            "",
        ]
        for a in self.diagnostics.adapters:
            lines.append(
                f"- `{a.source_id}`: {a.status} hits={a.hits} ({a.elapsed_ms} ms) {a.detail}"
            )
        lines.append("")
        return "\n".join(lines)

    def model_dump_public(self) -> dict[str, Any]:
        return self.model_dump()
