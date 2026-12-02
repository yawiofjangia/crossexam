import pytest

from src.adapters.base import AdapterResult, BaseAdapter, CircuitBreaker
from src.schemas.docket import RawHit


class FlakyAdapter(BaseAdapter):
    source_id = "flaky"

    def __init__(self, *, fail: bool = True, **kwargs):
        super().__init__(**kwargs)
        self.fail = fail

    async def _fetch(self, query: str):
        if self.fail:
            raise RuntimeError("boom")
        return {"ok": True}

    def _parse(self, raw, *, query: str, rail: str):
        return [
            RawHit(
                url="https://example.com/a",
                title="A",
                snippet="supporting evidence",
                source_id=self.source_id,
                rail=rail,  # type: ignore[arg-type]
                query=query,
            )
        ]


class TimeoutAdapter(BaseAdapter):
    source_id = "slow"

    async def _fetch(self, query: str):
        raise TimeoutError("slow timed out")

    def _parse(self, raw, *, query: str, rail: str):
        return []


@pytest.mark.asyncio
async def test_adapter_failure_isolated():
    adapter = FlakyAdapter(fail=True)
    result = await adapter.search("test claim", rail="pro")
    assert isinstance(result, AdapterResult)
    assert result.hits == []
    assert result.diag is not None
    assert result.diag.status == "failed"
    assert adapter.circuit.failures == 1


@pytest.mark.asyncio
async def test_adapter_timeout_status():
    adapter = TimeoutAdapter()
    result = await adapter.search("test claim", rail="con")
    assert result.diag is not None
    assert result.diag.status == "timeout"


@pytest.mark.asyncio
async def test_circuit_opens_after_threshold():
    adapter = FlakyAdapter(fail=True)
    adapter.circuit = CircuitBreaker(threshold=2)
    await adapter.search("a", rail="pro")
    await adapter.search("b", rail="pro")
    assert adapter.circuit.open is True
    third = await adapter.search("c", rail="pro")
    assert third.diag is not None
    assert third.diag.status == "circuit_open"


@pytest.mark.asyncio
async def test_fixture_wikipedia_loads(tmp_path):
    from src.adapters.wikipedia import WikipediaAdapter

    # Point at real repo fixtures
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[2]
    adapter = WikipediaAdapter(
        use_fixtures=True,
        fixture_dir=str(root / "fixtures" / "cached"),
        fixture_key="mrna-hospitalization",
    )
    result = await adapter.search("evidence supporting mrna", rail="pro")
    assert result.diag is not None
    assert result.diag.status == "ok"
    assert len(result.hits) >= 1
    assert "wikipedia.org" in result.hits[0].url or "wikidata.org" in result.hits[0].url
