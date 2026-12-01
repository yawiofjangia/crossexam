from src.schemas.docket import (
    ClaimInfo,
    Confidence,
    Docket,
    EvidenceCard,
)


def test_docket_schema_roundtrip_and_markdown():
    d = Docket(
        id="dock_test123",
        status="ready",
        claim=ClaimInfo(raw="Claim A", canonical="Claim A"),
        sides={
            "pro": [
                EvidenceCard(
                    id="ev_1",
                    side="pro",
                    summary="Supports: yes",
                    snippet="snippet pro",
                    url="https://example.com/pro",
                    source="wikipedia",
                    score=0.5,
                )
            ],
            "con": [
                EvidenceCard(
                    id="ev_2",
                    side="con",
                    summary="Challenges: maybe",
                    snippet="snippet con",
                    url="https://example.com/con",
                    source="arxiv",
                    score=0.4,
                )
            ],
        },
        confidence=Confidence(band="medium", rationale="both rails"),
        synthesis_mode="extractive",
    )
    payload = d.model_dump()
    assert payload["id"] == "dock_test123"
    assert "pro" in payload["sides"]
    assert payload["synthesis_mode"] == "extractive"
    restored = Docket.model_validate(payload)
    assert restored.sides["pro"][0].url.endswith("/pro")
    md = restored.to_markdown()
    assert "Evidence Docket" in md
    assert "Prosecutor" in md
    assert "Defense" in md
    assert "https://example.com/pro" in md
