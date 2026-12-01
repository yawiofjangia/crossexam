from src.pipeline.scorer import dedupe, score_rail
from src.schemas.docket import RawHit


def _hit(url: str, title: str, source: str = "wikipedia") -> RawHit:
    return RawHit(
        url=url,
        title=title,
        snippet=f"{title} hospitalization vaccine evidence",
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


def test_score_rail_returns_top_k():
    hits = [
        _hit("https://ex.com/1", "mRNA vaccines hospitalization study", "crossref"),
        _hit("https://ex.com/2", "mRNA vaccines hospitalization review", "arxiv"),
        _hit("https://ex.com/3", "unrelated gardening tips", "reddit"),
    ]
    scored = score_rail(hits, ["mrna", "vaccines", "hospitalization"], top_k=2)
    assert len(scored) <= 2
    assert scored[0][1] >= scored[-1][1]
