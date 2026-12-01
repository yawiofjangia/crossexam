"""FastAPI gateway: dockets, health, static UI."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.pipeline.orchestrator import run_pipeline
from src.schemas.docket import Docket, new_docket_id
from src.store.memory import DocketStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("crossexam.api")

ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = ROOT / "fixtures"
WEB_DIR = ROOT / "web"

store = DocketStore(persist_dir=ROOT / "dockets")

app = FastAPI(title="CrossExam", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- simple IP token bucket -------------------------------------------------
_buckets: dict[str, deque[float]] = defaultdict(deque)
RATE_LIMIT = 20  # requests
RATE_WINDOW = 60.0  # seconds


def _rate_limit(ip: str) -> None:
    now = time.time()
    q = _buckets[ip]
    while q and now - q[0] > RATE_WINDOW:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        raise HTTPException(status_code=429, detail="Rate limit exceeded — try again shortly.")
    q.append(now)


class CreateDocketRequest(BaseModel):
    claim: str = Field(..., min_length=8, max_length=500)
    fixture: str | None = None
    locale: str | None = None


def _load_fixture_catalog() -> list[dict[str, Any]]:
    path = FIXTURES_DIR / "claims.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _baked_docket(fixture_id: str) -> Docket | None:
    path = FIXTURES_DIR / "dockets" / f"{fixture_id}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return Docket.model_validate(data)


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "ok": True,
        "service": "crossexam",
        "llm_mode": "extractive_default",
        "fixtures": [c["id"] for c in _load_fixture_catalog()],
    }


@app.get("/api/fixtures")
async def list_fixtures() -> dict[str, Any]:
    return {"fixtures": _load_fixture_catalog()}


@app.post("/api/dockets")
async def create_docket(body: CreateDocketRequest, request: Request) -> dict[str, Any]:
    _rate_limit(request.client.host if request.client else "unknown")
    claim = body.claim.strip()
    fixture_id = body.fixture

    # Optional instant path for camera demos when ?instant=1 was used historically;
    # default fixture path runs the real pipeline against cached adapter payloads.
    if fixture_id and body.locale == "instant-baked":
        baked = _baked_docket(fixture_id)
        if baked is not None:
            baked.id = new_docket_id()
            baked.claim.raw = claim or baked.claim.raw
            store.put(baked)
            return {"docketId": baked.id, "status": baked.status}

    docket_id = new_docket_id()
    placeholder = Docket(
        id=docket_id,
        status="queued",
        claim={"raw": claim, "canonical": claim},
    )
    store.put(placeholder)

    use_fixtures = bool(fixture_id)
    fixture_key = fixture_id

    async def job() -> None:
        try:
            async def on_progress(d: Docket) -> None:
                store.put(d)

            result = await run_pipeline(
                claim,
                docket_id=docket_id,
                use_fixtures=use_fixtures,
                fixture_dir=str(FIXTURES_DIR / "cached"),
                fixture_key=fixture_key,
                on_progress=on_progress,
            )
            store.put(result)
        except ValueError as exc:
            failed = store.get(docket_id) or placeholder
            failed.status = "failed"
            failed.message = str(exc)
            store.put(failed)
        except Exception as exc:  # noqa: BLE001
            logger.exception("pipeline failed")
            failed = store.get(docket_id) or placeholder
            failed.status = "failed"
            failed.message = f"Pipeline error: {exc}"
            store.put(failed)

    asyncio.create_task(job())
    return {"docketId": docket_id, "status": "queued"}


@app.get("/api/dockets/{docket_id}")
async def get_docket(docket_id: str) -> dict[str, Any]:
    docket = store.get(docket_id)
    if not docket:
        raise HTTPException(status_code=404, detail="Docket not found")
    return docket.model_dump()


@app.get("/api/dockets/{docket_id}/markdown")
async def get_docket_markdown(docket_id: str) -> PlainTextResponse:
    docket = store.get(docket_id)
    if not docket:
        raise HTTPException(status_code=404, detail="Docket not found")
    return PlainTextResponse(docket.to_markdown(), media_type="text/markdown")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
