"""Dual-rail + adapter resilience with mocked HTTP (respx)."""

from __future__ import annotations

import httpx
import pytest
import respx

from src.adapters.base import BaseAdapter, CircuitBreaker
from src.adapters.crossref import CrossrefAdapter
from src.adapters.hackernews import HackerNewsAdapter
from src.adapters.wikipedia import WikipediaAdapter
from src.pipeline.orchestrator import run_pipeline
from src.schemas.docket import RawHit


class StaticAdapter(BaseAdapter):
    source_id = "static"

    def __init__(self, hits: list[RawHit], **kwargs):
        super().__init__(**kwargs)
        self._hits = hits

    async def _fetch(self, query: str):
        return {"ok": True}

    def _parse(self, raw, *, query: str, rail: str):
        out = []
        for h in self._hits:
            out.append(h.model_copy(update={"rail": rail, "query": query}))  # type: ignore[arg-type]
        return out


class BoomAdapter(BaseAdapter):
    source_id = "boom"

    async def _fetch(self, query: str):
        raise RuntimeError("forced adapter failure")

    def _parse(self, raw, *, query: str, rail: str):
        return []


@pytest.mark.asyncio
async def test_dual_rail_keeps_separate_card_lists():
    pro_hit = RawHit(
        url="https://example.com/pro",
        title="Supporting study on vaccine hospitalization",
        snippet="evidence supporting reduced hospitalization from vaccines",
        source_id="static",
        rail="pro",
    )
    con_hit = RawHit(
        url="https://example.com/con",
        title="Criticism of vaccine hospitalization claims",
        snippet="criticism limitations risks disputed hospitalization figures",
        source_id="static",
        rail="con",
    )
    adapters = [
        StaticAdapter([pro_hit, con_hit]),
        StaticAdapter(
            [
                pro_hit.model_copy(update={"url": "https://example.com/pro-2"}),
                con_hit.model_copy(update={"url": "https://example.com/con-2"}),
            ]
        ),
    ]
    docket = await run_pipeline(
        "mRNA vaccines reduce hospitalization from COVID-19",
        adapters=adapters,
    )
    assert docket.sides["pro"]
    assert docket.sides["con"]
    assert all(c.side == "pro" for c in docket.sides["pro"])
    assert all(c.side == "con" for c in docket.sides["con"])


@pytest.mark.asyncio
async def test_forced_adapter_failure_yields_degraded_not_crash():
    good = StaticAdapter(
        [
            RawHit(
                url="https://example.com/ok-pro",
                title="mRNA vaccines hospitalization evidence supporting",
                snippet="evidence supporting mRNA vaccines reduce hospitalization",
                source_id="static",
                rail="pro",
            ),
            RawHit(
                url="https://example.com/ok-con",
                title="mRNA vaccines hospitalization criticism limitations",
                snippet="criticism of mRNA vaccines hospitalization claims risks",
                source_id="static",
                rail="con",
            ),
        ]
    )
    docket = await run_pipeline(
        "mRNA vaccines reduce hospitalization from COVID-19",
        adapters=[good, BoomAdapter()],
    )
    assert docket.status == "degraded"
    assert docket.sides["pro"] or docket.sides["con"]
    statuses = {a.source_id: a.status for a in docket.diagnostics.adapters}
    assert statuses.get("boom") == "failed"
    assert statuses.get("static") == "ok"


@pytest.fixture
def no_proxy_env(monkeypatch):
    """respx + explicit proxy mounts fight; drop egress proxy for transport mocks."""
    for key in (
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
    ):
        monkeypatch.delenv(key, raising=False)


@pytest.mark.asyncio
async def test_wikipedia_429_backoff_then_ok(no_proxy_env):
    adapter = WikipediaAdapter()
    adapter.circuit = CircuitBreaker()

    with respx.mock(assert_all_called=False) as router:
        wiki_api = router.get("https://en.wikipedia.org/w/api.php").mock(
            side_effect=[
                httpx.Response(429, json={"error": "rate"}),
                httpx.Response(
                    200,
                    json=[
                        "q",
                        ["MRNA vaccine"],
                        ["desc"],
                        ["https://en.wikipedia.org/wiki/MRNA_vaccine"],
                    ],
                ),
            ]
        )
        router.get(
            "https://en.wikipedia.org/api/rest_v1/page/summary/MRNA_vaccine"
        ).mock(
            return_value=httpx.Response(
                200,
                json={
                    "title": "MRNA vaccine",
                    "extract": "mRNA vaccines reduce hospitalization.",
                    "content_urls": {
                        "desktop": {
                            "page": "https://en.wikipedia.org/wiki/MRNA_vaccine"
                        }
                    },
                },
            )
        )
        router.get("https://www.wikidata.org/w/api.php").mock(
            return_value=httpx.Response(200, json={"search": []})
        )

        result = await adapter.search("evidence supporting mrna", rail="pro")

    assert result.diag is not None
    assert result.diag.status == "ok"
    assert wiki_api.call_count == 2
    assert len(result.hits) >= 1


@pytest.mark.asyncio
async def test_crossref_and_hn_mocked_dual_rail(no_proxy_env):
    with respx.mock(assert_all_called=False) as router:
        router.get("https://api.crossref.org/works").mock(
            return_value=httpx.Response(
                200,
                json={
                    "message": {
                        "items": [
                            {
                                "title": ["mRNA vaccines hospitalization RCT"],
                                "abstract": "Evidence supporting reduced hospitalization.",
                                "DOI": "10.1000/test",
                                "URL": "https://doi.org/10.1000/test",
                            }
                        ]
                    }
                },
            )
        )
        router.get("https://hn.algolia.com/api/v1/search").mock(
            return_value=httpx.Response(
                200,
                json={
                    "hits": [
                        {
                            "title": "Criticism of mRNA hospitalization claims",
                            "url": "https://news.ycombinator.com/item?id=1",
                            "objectID": "1",
                            "created_at": "2024-01-01T00:00:00.000Z",
                        }
                    ]
                },
            )
        )
        docket = await run_pipeline(
            "mRNA vaccines reduce hospitalization from COVID-19",
            adapters=[CrossrefAdapter(), HackerNewsAdapter()],
        )

    assert docket.status in {"ready", "degraded"}
    assert docket.sides["pro"] or docket.sides["con"]
    assert docket.diagnostics.adapters
    for a in docket.diagnostics.adapters:
        assert a.status in {"ok", "failed", "timeout", "skipped", "circuit_open"}
        assert hasattr(a, "detail")
