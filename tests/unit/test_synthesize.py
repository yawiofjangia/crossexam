from src.pipeline.synthesize import synthesize
from src.schemas.docket import RawHit


def _scored(url: str, title: str, side: str):
    hit = RawHit(
        url=url,
        title=title,
        snippet=f"{title} evidence snippet",
        source_id="wikipedia",
        rail=side,  # type: ignore[arg-type]
    )
    return (hit, 0.6)


def test_extractive_without_llm_key(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    pro, con, mode = synthesize(
        [_scored("https://a.example/1", "Support study", "pro")],
        [_scored("https://b.example/2", "Challenge study", "con")],
        claim_text="mRNA vaccines reduce hospitalization",
    )
    assert mode == "extractive"
    assert len(pro) == 1 and len(con) == 1
    assert pro[0].side == "pro" and con[0].side == "con"
    assert pro[0].url.startswith("http")


def test_llm_key_falls_back_silently(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "not-a-real-key")
    pro, con, mode = synthesize(
        [_scored("https://a.example/1", "Support study", "pro")],
        [_scored("https://b.example/2", "Challenge study", "con")],
        claim_text="mRNA vaccines reduce hospitalization",
    )
    assert mode == "extractive"
    assert pro and con
