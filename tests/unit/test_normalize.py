import pytest

from src.pipeline.normalize import normalize_claim


def test_normalize_extracts_keywords_and_stance_hints():
    n = normalize_claim("mRNA vaccines reduce hospitalization from COVID-19")
    assert n.canonical_text.startswith("mRNA")
    assert "mrna" in n.keywords or "vaccines" in n.keywords
    assert n.stance_hints["pro"]
    assert n.stance_hints["con"]
    assert "criticism" in n.stance_hints["con"][0] or "limitations" in n.stance_hints["con"][1]


def test_normalize_rejects_short_claim():
    with pytest.raises(ValueError):
        normalize_claim("short")
