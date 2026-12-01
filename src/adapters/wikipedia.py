"""Wikipedia REST + Wikidata wbsearch adapters (free/public)."""

from __future__ import annotations

from typing import Any

from src.schemas.docket import RawHit

from .base import BaseAdapter


class WikipediaAdapter(BaseAdapter):
    source_id = "wikipedia"

    async def _fetch(self, query: str) -> Any:
        # Opensearch for titles, then summary for top hits.
        search = await self._get_json(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "opensearch",
                "search": query,
                "limit": self.max_results,
                "namespace": 0,
                "format": "json",
            },
        )
        titles: list[str] = []
        if isinstance(search, list) and len(search) >= 2:
            titles = list(search[1])[: self.max_results]

        pages: list[dict[str, Any]] = []
        for title in titles:
            try:
                summary = await self._get_json(
                    f"https://en.wikipedia.org/api/rest_v1/page/summary/{title.replace(' ', '_')}"
                )
                pages.append(summary)
            except Exception:  # noqa: BLE001 — keep other titles
                pages.append({"title": title, "extract": "", "content_urls": {}})

        # Light Wikidata entity search for entity grounding
        try:
            wd = await self._get_json(
                "https://www.wikidata.org/w/api.php",
                params={
                    "action": "wbsearchentities",
                    "search": query,
                    "language": "en",
                    "limit": 3,
                    "format": "json",
                },
            )
        except Exception:  # noqa: BLE001
            wd = {"search": []}

        return {"pages": pages, "wikidata": wd}

    def _parse(self, raw: Any, *, query: str, rail: str) -> list[RawHit]:
        hits: list[RawHit] = []
        for page in raw.get("pages") or []:
            title = page.get("title") or page.get("displaytitle") or "Wikipedia"
            extract = (page.get("extract") or page.get("description") or "")[:400]
            urls = page.get("content_urls") or {}
            desktop = urls.get("desktop") or {}
            url = desktop.get("page") or page.get("content_urls", {}).get("page")
            if not url:
                slug = title.replace(" ", "_")
                url = f"https://en.wikipedia.org/wiki/{slug}"
            hits.append(
                RawHit(
                    url=url,
                    title=title,
                    snippet=extract or f"Wikipedia article related to: {query}",
                    source_id=self.source_id,
                    rail=rail,  # type: ignore[arg-type]
                    query=query,
                )
            )
        for ent in (raw.get("wikidata") or {}).get("search") or []:
            label = ent.get("label") or ent.get("id")
            desc = ent.get("description") or ""
            qid = ent.get("id")
            if not qid:
                continue
            hits.append(
                RawHit(
                    url=f"https://www.wikidata.org/wiki/{qid}",
                    title=f"Wikidata: {label}",
                    snippet=desc[:400] or f"Wikidata entity for {query}",
                    source_id="wikidata",
                    rail=rail,  # type: ignore[arg-type]
                    query=query,
                )
            )
        return hits
