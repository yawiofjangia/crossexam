"""IP rate limit on POST /api/dockets — live builds only; fixtures exempt."""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.api import app as api_mod


def _client() -> TestClient:
    api_mod._reset_rate_limits()
    api_mod._store = None
    return TestClient(api_mod.app)


def test_live_posts_return_friendly_429_after_budget():
    client = _client()
    # Exhaust the live budget quickly with a tiny claim (still ≥ 8 chars).
    claim = "abcdefgh"  # valid length; pipeline may fail later — we only care about 429
    # Monkey the limit down so the test stays fast/deterministic.
    original = api_mod.RATE_LIMIT
    api_mod.RATE_LIMIT = 3
    try:
        for i in range(3):
            res = client.post("/api/dockets", json={"claim": f"{claim}-{i}"})
            assert res.status_code == 200, res.text
            assert "docketId" in res.json()

        blocked = client.post("/api/dockets", json={"claim": f"{claim}-blocked"})
        assert blocked.status_code == 429
        body = blocked.json()
        assert body["ok"] is False
        assert body["error"] == "rate_limited"
        assert "retry_after_seconds" in body
        assert "message" in body
        assert blocked.headers.get("retry-after")
    finally:
        api_mod.RATE_LIMIT = original
        api_mod._reset_rate_limits()


def test_fixture_posts_exempt_from_live_budget():
    client = _client()
    original = api_mod.RATE_LIMIT
    api_mod.RATE_LIMIT = 2
    try:
        # Burn the live budget.
        for i in range(2):
            res = client.post("/api/dockets", json={"claim": f"liveclaim{i}"})
            assert res.status_code == 200

        live_blocked = client.post("/api/dockets", json={"claim": "liveclaimXX"})
        assert live_blocked.status_code == 429

        # Fixture / demo path must still succeed.
        fixture = client.post(
            "/api/dockets",
            json={
                "claim": "mRNA vaccines reduce hospitalization from COVID-19",
                "fixture": "mrna-hospitalization",
            },
        )
        assert fixture.status_code == 200, fixture.text
        assert "docketId" in fixture.json()

        baked = client.post(
            "/api/dockets",
            json={
                "claim": "mRNA vaccines reduce hospitalization from COVID-19",
                "fixture": "mrna-hospitalization",
                "locale": "instant-baked",
            },
        )
        assert baked.status_code == 200, baked.text
        assert baked.json()["status"] in {"ready", "degraded"}
    finally:
        api_mod.RATE_LIMIT = original
        api_mod._reset_rate_limits()
