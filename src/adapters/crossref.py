"""CrossRef works API (free/public, polite pool)."""

from __future__ import annotations

from typing import Any

from src.schemas.docket import RawHit

from .base import BaseAdapter


class CrossrefAdapter(BaseAdapter):
    source_id = "crossref"

    async def _fetch(self, query: str) -> Any:
        return await self._get_json(
            "https://api.crossref.org/works",
            params={
                "query": query,
                "rows": self.max_results,
                "select": "DOI,title,abstract,published-print,published-online,URL,author,container-title",
            },
            headers={"User-Agent": "CrossExam/0.1 (mailto:jiangyongze@gmail.com)"},
        )

    def _parse(self, raw: Any, *, query: str, rail: str) -> list[RawHit]:
        hits: list[RawHit] = []
        items = ((raw or {}).get("message") or {}).get("items") or []
        for item in items:
            titles = item.get("title") or ["Untitled"]
            title = titles[0] if titles else "Untitled"
            abstract = item.get("abstract") or ""
            # Strip simple JATS tags if present
            if "<" in abstract:
                import re

                abstract = re.sub(r"<[^>]+>", " ", abstract)
            snippet = (abstract or f"Scholarly work related to: {query}")[:400]
            doi = item.get("DOI")
            url = item.get("URL") or (f"https://doi.org/{doi}" if doi else "")
            if not url:
                continue
            published = None
            for key in ("published-print", "published-online"):
                parts = ((item.get(key) or {}).get("date-parts") or [[]])[0]
                if parts:
                    published = "-".join(str(p) for p in parts)
                    break
            hits.append(
                RawHit(
                    url=url,
                    title=title,
                    snippet=snippet.strip(),
                    published_at=published,
                    source_id=self.source_id,
                    rail=rail,  # type: ignore[arg-type]
                    query=query,
                )
            )
        return hits
