"""Reddit public JSON search (optional; free, no key)."""

from __future__ import annotations

from typing import Any

from src.schemas.docket import RawHit

from .base import BaseAdapter


class RedditAdapter(BaseAdapter):
    source_id = "reddit"
    timeout_ms = 10_000

    async def _fetch(self, query: str) -> Any:
        return await self._get_json(
            "https://www.reddit.com/search.json",
            params={
                "q": query,
                "sort": "relevance",
                "t": "year",
                "limit": self.max_results,
                "type": "link",
            },
        )

    def _parse(self, raw: Any, *, query: str, rail: str) -> list[RawHit]:
        hits: list[RawHit] = []
        children = ((raw or {}).get("data") or {}).get("children") or []
        for child in children:
            data = child.get("data") or {}
            title = data.get("title") or "Reddit post"
            permalink = data.get("permalink") or ""
            url = data.get("url_overridden_by_dest") or data.get("url")
            if permalink:
                cite = f"https://www.reddit.com{permalink}"
            elif url:
                cite = url
            else:
                continue
            snippet = (data.get("selftext") or data.get("title") or "")[:400]
            created = data.get("created_utc")
            published = None
            if isinstance(created, (int, float)):
                from datetime import datetime, timezone

                published = datetime.fromtimestamp(created, tz=timezone.utc).date().isoformat()
            hits.append(
                RawHit(
                    url=cite,
                    title=title,
                    snippet=snippet or f"Reddit discussion of: {query}",
                    published_at=published,
                    source_id=self.source_id,
                    rail=rail,  # type: ignore[arg-type]
                    query=query,
                )
            )
        return hits
