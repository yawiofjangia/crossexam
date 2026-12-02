from src.pipeline.scorer import dedupe, diversify, relevance, score_rail, source_diversity_score
from src.schemas.docket import RawHit


def _hit(
    url: str,
    title: str,
    source: str = "wikipedia",
    snippet: str | None = None,
) -> RawHit:
    return RawHit(
        url=url,
        title=title,
        snippet=snippet or f"{title} hospitalization vaccine evidence",
        source_id=source,
        rail="pro",
        query="test",
    )


def test_dedupe_by_url_and_title():
    hits = [
        _hit("https://ex.com/a", "COVID vaccine effectiveness"),
        _hit("https://ex.com/a/", "COVID vaccine effectiveness"),
        _hit("https://ex.com/b", "Completely different topic about oceans"),
    ]
    out = dedupe(hits)
    assert len(out) == 2
    assert {h.url.rstrip("/").lower() for h in out} == {
        "https://ex.com/a",
        "https://ex.com/b",
    }


def test_dedupe_near_duplicate_titles_golden():
    """Golden: near-identical titles collapse even across hosts."""
    hits = [
        _hit("https://journal.example/1", "mRNA vaccine hospitalization outcomes study"),
        _hit(
            "https://mirror.example/1",
            "mRNA vaccine hospitalization outcomes study!",
        ),
        _hit(
            "https://news.example/2",
            "mRNA vaccine hospitalization outcomes study",
        ),
        _hit("https://other.example/3", "Ocean salinity trends in the Pacific"),
    ]
    out = dedupe(hits, title_threshold=0.85)
    assert len(out) == 2
    assert out[0].url == "https://journal.example/1"
    assert out[1].url == "https://other.example/3"


def test_score_rail_returns_top_k():
    hits = [
        _hit("https://ex.com/1", "mRNA vaccines hospitalization study", "crossref"),
        _hit("https://ex.com/2", "mRNA vaccines hospitalization review", "arxiv"),
        _hit("https://ex.com/3", "unrelated gardening tips", "reddit"),
    ]
    scored = score_rail(hits, ["mrna", "vaccines", "hospitalization"], top_k=2)
    assert len(scored) <= 2
    assert scored[0][1] >= scored[-1][1]


def test_diversify_prefers_new_hosts_and_sources():
    scored = [
        (_hit("https://a.example/1", "alpha vaccine study", "crossref"), 0.9),
        (_hit("https://a.example/2", "beta vaccine study", "crossref"), 0.88),
        (_hit("https://b.example/3", "gamma vaccine study", "wikipedia"), 0.7),
    ]
    picked = diversify(scored, top_k=2)
    hosts = {h.url for h, _ in picked}
    assert "https://a.example/1" in hosts
    assert "https://b.example/3" in hosts


def test_relevance_and_diversity_helpers():
    hit = _hit(
        "https://arxiv.org/abs/1",
        "mRNA vaccines hospitalization",
        "arxiv",
        snippet="mRNA vaccines reduce hospitalization",
    )
    score = relevance(hit, ["mrna", "vaccines", "hospitalization"])
    assert score > 0.2
    diversity = source_diversity_score(
        [hit],
        [_hit("https://en.wikipedia.org/wiki/X", "Vaccines", "wikipedia")],
    )
    assert 0.0 < diversity <= 1.0
