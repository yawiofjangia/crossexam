from .arxiv import ArxivAdapter
from .base import AdapterResult, BaseAdapter, CircuitBreaker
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
]


def default_adapters(
    *,
    use_fixtures: bool = False,
    fixture_dir: str | None = None,
    fixture_key: str | None = None,
) -> list[BaseAdapter]:
    """Shared adapter pool used by both rails."""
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
