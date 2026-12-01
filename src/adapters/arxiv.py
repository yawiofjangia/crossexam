"""arXiv Atom API (free/public)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

from src.schemas.docket import RawHit

from .base import BaseAdapter

ATOM_NS = {"a": "http://www.w3.org/2005/Atom"}


class ArxivAdapter(BaseAdapter):
    source_id = "arxiv"

    async def _fetch(self, query: str) -> Any:
        text = await self._get_text(
            "https://export.arxiv.org/api/query",
            params={
                "search_query": f"all:{query}",
                "start": 0,
                "max_results": self.max_results,
            },
        )
        return {"atom": text}

    def _parse(self, raw: Any, *, query: str, rail: str) -> list[RawHit]:
        hits: list[RawHit] = []
        atom = raw.get("atom") if isinstance(raw, dict) else raw
        if not atom:
            return hits
        try:
            root = ET.fromstring(atom)
        except ET.ParseError:
            return hits
        for entry in root.findall("a:entry", ATOM_NS):
            title_el = entry.find("a:title", ATOM_NS)
            summary_el = entry.find("a:summary", ATOM_NS)
            id_el = entry.find("a:id", ATOM_NS)
            published_el = entry.find("a:published", ATOM_NS)
            title = (title_el.text or "arXiv paper").strip().replace("\n", " ")
            summary = (summary_el.text or "").strip().replace("\n", " ")[:400]
            url = (id_el.text or "").strip()
            published = (published_el.text or None)
            if published:
                published = published[:10]
            if not url:
                continue
            hits.append(
                RawHit(
                    url=url,
                    title=title,
                    snippet=summary or f"arXiv paper related to: {query}",
                    published_at=published,
                    source_id=self.source_id,
                    rail=rail,  # type: ignore[arg-type]
                    query=query,
                )
            )
        return hits
