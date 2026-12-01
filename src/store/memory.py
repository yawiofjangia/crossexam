"""In-memory docket store with optional JSON file mirror."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from src.schemas.docket import Docket


class DocketStore:
    def __init__(self, persist_dir: str | Path | None = "dockets") -> None:
        self._lock = threading.Lock()
        self._items: dict[str, Docket] = {}
        self.persist_dir = Path(persist_dir) if persist_dir else None
        if self.persist_dir:
            self.persist_dir.mkdir(parents=True, exist_ok=True)

    def put(self, docket: Docket) -> Docket:
        with self._lock:
            self._items[docket.id] = docket
            if self.persist_dir:
                path = self.persist_dir / f"{docket.id}.json"
                path.write_text(
                    json.dumps(docket.model_dump(), indent=2),
                    encoding="utf-8",
                )
        return docket

    def get(self, docket_id: str) -> Docket | None:
        with self._lock:
            return self._items.get(docket_id)

    def list_ids(self) -> list[str]:
        with self._lock:
            return list(self._items.keys())
