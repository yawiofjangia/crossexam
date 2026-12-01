import pytest

from src.pipeline.orchestrator import run_pipeline


@pytest.mark.asyncio
async def test_offline_pipeline_produces_valid_docket():
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[2]
    docket = await run_pipeline(
        "mRNA vaccines reduce hospitalization from COVID-19",
        use_fixtures=True,
        fixture_dir=str(root / "fixtures" / "cached"),
        fixture_key="mrna-hospitalization",
    )
    assert docket.status in {"ready", "degraded"}
    assert docket.synthesis_mode == "extractive"
    assert docket.sides["pro"], "expected pro cards"
    assert docket.sides["con"], "expected con cards"
    for side in ("pro", "con"):
        for card in docket.sides[side]:
            assert card.url.startswith("http")
            assert card.source
            assert card.snippet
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
