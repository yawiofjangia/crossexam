"""Source adapters — imported lazily so cold start stays light."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .base import AdapterResult, BaseAdapter, CircuitBreaker

if TYPE_CHECKING:
    from .arxiv import ArxivAdapter
    from .crossref import CrossrefAdapter
    from .hackernews import HackerNewsAdapter
    from .reddit import RedditAdapter
    from .wikipedia import WikipediaAdapter

__all__ = [
    "AdapterResult",
    "ArxivAdapter",
    "BaseAdapter",
    "CircuitBreaker",
    "CrossrefAdapter",
    "HackerNewsAdapter",
    "RedditAdapter",
    "WikipediaAdapter",
    "adapter_source_ids",
    "default_adapters",
]


def adapter_source_ids() -> list[str]:
    """Declared adapter ids without constructing clients."""
    return ["wikipedia", "crossref", "arxiv", "hackernews", "reddit"]


def default_adapters(
    *,
    use_fixtures: bool = False,
    fixture_dir: str | None = None,
    fixture_key: str | None = None,
) -> list[BaseAdapter]:
    """Shared adapter pool used by both rails (constructed per job)."""
    # Lazy imports keep `import src.api.app` free of adapter module side effects.
    from .arxiv import ArxivAdapter
    from .crossref import CrossrefAdapter
    from .hackernews import HackerNewsAdapter
    from .reddit import RedditAdapter
    from .wikipedia import WikipediaAdapter

    kwargs = {
        "use_fixtures": use_fixtures,
        "fixture_dir": fixture_dir,
        "fixture_key": fixture_key,
    }
    return [
        WikipediaAdapter(**kwargs),
        CrossrefAdapter(**kwargs),
        ArxivAdapter(**kwargs),
        HackerNewsAdapter(**kwargs),
        RedditAdapter(**kwargs),
    ]


def __getattr__(name: str):
    # Support `from src.adapters import WikipediaAdapter` without eager imports.
    mapping = {
        "ArxivAdapter": "src.adapters.arxiv",
        "CrossrefAdapter": "src.adapters.crossref",
        "HackerNewsAdapter": "src.adapters.hackernews",
        "RedditAdapter": "src.adapters.reddit",
        "WikipediaAdapter": "src.adapters.wikipedia",
    }
    if name in mapping:
        import importlib

        mod = importlib.import_module(mapping[name])
        value = getattr(mod, name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
