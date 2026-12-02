"""Adapter base: timeout, budget, circuit breaker, optional fixture cache."""

from __future__ import annotations

import json
import logging
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from src.schemas.docket import AdapterDiag, RawHit

logger = logging.getLogger(__name__)

USER_AGENT = "CrossExam/0.1 (hackathon; +https://github.com/yawiofjangia/crossexam)"
DEFAULT_TIMEOUT_MS = 8_000
DEFAULT_MAX_RESULTS = 5


def _httpx_client(**kwargs: Any) -> httpx.AsyncClient:
    """Build an AsyncClient that survives broken NO_PROXY entries (e.g. `[::1]`).

    httpx's env proxy parser rejects bracketed IPv6 in NO_PROXY. We honor an
    explicit HTTPS_PROXY/HTTP_PROXY when present and otherwise disable trust_env.
    """
    proxy = os.getenv("HTTPS_PROXY") or os.getenv("HTTP_PROXY") or os.getenv("https_proxy") or os.getenv("http_proxy")
    opts: dict[str, Any] = {"follow_redirects": True, "trust_env": False}
    opts.update(kwargs)
    if proxy:
        opts["proxy"] = proxy
    return httpx.AsyncClient(**opts)


@dataclass
class CircuitBreaker:
    """Per-adapter circuit for a single job (or process lifetime)."""

    failures: int = 0
    open: bool = False
    threshold: int = 2

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.threshold:
            self.open = True

    def record_success(self) -> None:
        self.failures = 0
        self.open = False


@dataclass
class AdapterResult:
    hits: list[RawHit] = field(default_factory=list)
    diag: AdapterDiag | None = None


class BaseAdapter(ABC):
    source_id: str = "base"
    timeout_ms: int = DEFAULT_TIMEOUT_MS
    max_results: int = DEFAULT_MAX_RESULTS

    def __init__(
        self,
        *,
        use_fixtures: bool = False,
        fixture_dir: str | None = None,
        fixture_key: str | None = None,
        circuit: CircuitBreaker | None = None,
    ) -> None:
        self.use_fixtures = use_fixtures
        self.fixture_dir = Path(fixture_dir) if fixture_dir else Path("fixtures/cached")
        self.fixture_key = fixture_key
        self.circuit = circuit or CircuitBreaker()
        self._cache: dict[str, Any] = {}

    async def search(self, query: str, *, rail: str = "neutral") -> AdapterResult:
        if self.circuit.open:
            return AdapterResult(
                diag=AdapterDiag(
                    source_id=self.source_id,
                    status="circuit_open",
                    detail="circuit open for this job",
                )
            )

        t0 = time.perf_counter()
        try:
            if self.use_fixtures:
                raw = self._load_fixture(query)
            else:
                raw = await self._fetch(query)
            hits = self._parse(raw, query=query, rail=rail)[: self.max_results]
            elapsed = int((time.perf_counter() - t0) * 1000)
            self.circuit.record_success()
            return AdapterResult(
                hits=hits,
                diag=AdapterDiag(
                    source_id=self.source_id,
                    status="ok",
                    elapsed_ms=elapsed,
                    hits=len(hits),
                ),
            )
        except TimeoutError as exc:
            self.circuit.record_failure()
            elapsed = int((time.perf_counter() - t0) * 1000)
            return AdapterResult(
                diag=AdapterDiag(
                    source_id=self.source_id,
                    status="timeout",
                    elapsed_ms=elapsed,
                    detail=str(exc),
                )
            )
        except Exception as exc:  # noqa: BLE001 — isolate adapter failures
            self.circuit.record_failure()
            elapsed = int((time.perf_counter() - t0) * 1000)
            logger.warning("adapter %s failed: %s", self.source_id, exc)
            return AdapterResult(
                diag=AdapterDiag(
                    source_id=self.source_id,
                    status="failed",
                    elapsed_ms=elapsed,
                    detail=str(exc)[:200],
                )
            )

    async def _get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        retries: int = 1,
    ) -> Any:
        hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if headers:
            hdrs.update(headers)
        timeout = self.timeout_ms / 1000.0
        last_exc: Exception | None = None
        backoff = 0.5
        for attempt in range(retries + 1):
            try:
                async with _httpx_client(timeout=timeout) as client:
                    resp = await client.get(url, params=params, headers=hdrs)
                    if resp.status_code in (429, 503) and attempt < retries:
                        import asyncio

                        await asyncio.sleep(backoff)
                        backoff = min(backoff * 4, 2.0)
                        continue
                    resp.raise_for_status()
                    return resp.json()
            except httpx.TimeoutException as exc:
                raise TimeoutError(f"{self.source_id} timed out after {self.timeout_ms}ms") from exc
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if attempt < retries:
                    import asyncio

                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 4, 2.0)
                    continue
                raise
        raise last_exc or RuntimeError("request failed")

    async def _get_text(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> str:
        timeout = self.timeout_ms / 1000.0
        try:
            async with _httpx_client(timeout=timeout) as client:
                resp = await client.get(
                    url,
                    params=params,
                    headers={"User-Agent": USER_AGENT},
                )
                resp.raise_for_status()
                return resp.text
        except httpx.TimeoutException as exc:
            raise TimeoutError(f"{self.source_id} timed out after {self.timeout_ms}ms") from exc

    def _fixture_path(self, query: str) -> Path:
        safe = "".join(c if c.isalnum() else "_" for c in query.lower())[:80]
        return self.fixture_dir / self.source_id / f"{safe}.json"

    def _load_fixture(self, query: str) -> Any:
        # Claim-scoped cache: fixtures/cached/<fixture_key>/<source_id>.json
        if self.fixture_key:
            keyed = self.fixture_dir / self.fixture_key / f"{self.source_id}.json"
            if keyed.exists():
                return json.loads(keyed.read_text(encoding="utf-8"))

        path = self._fixture_path(query)
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))

        index = self.fixture_dir / self.source_id / "_index.json"
        if index.exists():
            data = json.loads(index.read_text(encoding="utf-8"))
            q = query.lower()
            key = (self.fixture_key or "").lower()
            for k, payload in data.items():
                kl = k.lower()
                if (key and key in kl) or kl in q or any(tok in q for tok in kl.split()):
                    return payload
            if data:
                return next(iter(data.values()))
        raise FileNotFoundError(f"no fixture for {self.source_id}: {query!r}")

    def save_fixture(self, query: str, payload: Any) -> None:
        path = self._fixture_path(query)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @abstractmethod
    async def _fetch(self, query: str) -> Any:
        ...

    @abstractmethod
    def _parse(self, raw: Any, *, query: str, rail: str) -> list[RawHit]:
        ...
