"""Hacker News Algolia search API (free/public)."""

from __future__ import annotations

from typing import Any

from src.schemas.docket import RawHit

from .base import BaseAdapter


class HackerNewsAdapter(BaseAdapter):
    source_id = "hackernews"

    async def _fetch(self, query: str) -> Any:
        return await self._get_json(
            "https://hn.algolia.com/api/v1/search",
            params={
                "query": query,
                "tags": "story",
                "hitsPerPage": self.max_results,
            },
        )

    def _parse(self, raw: Any, *, query: str, rail: str) -> list[RawHit]:
        hits: list[RawHit] = []
        for item in (raw or {}).get("hits") or []:
            title = item.get("title") or item.get("story_title") or "HN story"
            url = item.get("url") or (
                f"https://news.ycombinator.com/item?id={item.get('objectID')}"
                if item.get("objectID")
                else ""
            )
            if not url:
                continue
            snippet = (item.get("story_text") or item.get("_highlightResult", {})
                       .get("title", {})
                       .get("value") or title)
            # Strip highlight tags
            if "<" in str(snippet):
                import re

                snippet = re.sub(r"<[^>]+>", "", str(snippet))
            created = item.get("created_at")
            published = created[:10] if isinstance(created, str) else None
            hits.append(
                RawHit(
                    url=url,
                    title=title,
                    snippet=str(snippet)[:400],
                    published_at=published,
                    source_id=self.source_id,
                    rail=rail,  # type: ignore[arg-type]
                    query=query,
                )
            )
        return hits
