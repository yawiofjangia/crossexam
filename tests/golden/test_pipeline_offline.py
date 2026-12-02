"""Offline dual-rail pipeline golden tests (fixture caches, no live HTTP)."""

from __future__ import annotations

import pathlib

import pytest

from src.pipeline.orchestrator import run_pipeline

ROOT = pathlib.Path(__file__).resolve().parents[2]
CACHE = ROOT / "fixtures" / "cached"

CLAIMS = [
    (
        "mrna-hospitalization",
        "mRNA vaccines reduce hospitalization from COVID-19",
    ),
    (
        "climate-human-cause",
        "Human activities are the primary cause of observed global warming since the mid-20th century",
    ),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("fixture_key,claim", CLAIMS)
async def test_dual_rail_both_sides_nonempty_on_fixtures(fixture_key: str, claim: str):
    docket = await run_pipeline(
        claim,
        use_fixtures=True,
        fixture_dir=str(CACHE),
        fixture_key=fixture_key,
    )
    assert docket.status in {"ready", "degraded"}
    assert docket.synthesis_mode == "extractive"
    assert docket.sides["pro"], f"{fixture_key}: expected pro cards"
    assert docket.sides["con"], f"{fixture_key}: expected con cards"
    for side in ("pro", "con"):
        for card in docket.sides[side]:
            assert card.url.startswith("http")
            assert card.source
            assert card.snippet
            assert card.side == side
    # Rails stay separate end-to-end
    assert all(c.side == "pro" for c in docket.sides["pro"])
    assert all(c.side == "con" for c in docket.sides["con"])
    assert docket.diagnostics.adapters
    assert docket.confidence.band in {"low", "medium", "high"}
    # Auditor fields present (may be empty lists)
    assert isinstance(docket.contradictions, list)
    assert isinstance(docket.gaps, list)


@pytest.mark.asyncio
async def test_offline_pipeline_schema_contract():
    docket = await run_pipeline(
        CLAIMS[0][1],
        use_fixtures=True,
        fixture_dir=str(CACHE),
        fixture_key=CLAIMS[0][0],
    )
    payload = docket.model_dump()
    for key in (
        "id",
        "status",
        "claim",
        "sides",
        "contradictions",
        "gaps",
        "confidence",
        "synthesis_mode",
        "diagnostics",
        "created_at",
    ):
        assert key in payload
