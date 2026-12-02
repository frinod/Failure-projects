"""
app/news/sources.py
===================
Free RSS news fetcher. No API key, no per-request rate limits beyond normal
HTTP politeness.

Default source: Google News RSS search, which accepts an arbitrary query and
returns recent headlines. A per-symbol query ("RELIANCE stock NSE") filters to
relevant news. The source list is pluggable so exchange/regulatory feeds (NSE
announcements, SEBI) can be added later with the same NewsItem shape.

Honesty note
------------
  Headlines are raw signal. Relevance filtering is keyword-based and
  imperfect; some items will be off-topic. Downstream sentiment treats this as
  a WEAK evidence source, never a prediction.

Parsing uses stdlib xml.etree (no feedparser dependency). Never raises -- on
any failure it returns an empty list with an error recorded on the result.
"""
from __future__ import annotations

import logging
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import List, Optional
from xml.etree import ElementTree as ET

logger = logging.getLogger(__name__)

_GOOGLE_NEWS_RSS = "https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"


@dataclass
class NewsItem:
    title: str
    link: str = ""
    published: str = ""
    source: str = ""

    def to_dict(self) -> dict:
        return {"title": self.title, "link": self.link,
                "published": self.published, "source": self.source}


@dataclass
class NewsFeed:
    symbol: str
    items: List[NewsItem] = field(default_factory=list)
    source: str = "google_news_rss"
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None


def _build_query(symbol: str) -> str:
    clean = symbol.replace(".NS", "").replace(".BO", "").strip()
    return urllib.parse.quote_plus(f"{clean} stock NSE share price")


def fetch_rss(symbol: str, limit: int = 15, timeout_s: float = 10.0) -> NewsFeed:
    """
    Fetch recent headlines for a symbol from Google News RSS. Blocking (run via
    asyncio.to_thread in the engine). Never raises.
    """
    feed = NewsFeed(symbol=symbol)
    url = _GOOGLE_NEWS_RSS.format(query=_build_query(symbol))
    try:
        import httpx
        resp = httpx.get(url, timeout=timeout_s,
                         headers={"User-Agent": "paper_trader/0.1 (+research)"})
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
    except Exception as exc:  # noqa: BLE001
        logger.debug("news fetch failed for %s: %s", symbol, exc)
        feed.error = str(exc)
        return feed

    items: List[NewsItem] = []
    # RSS: channel/item with title, link, pubDate, source.
    for item in root.iter("item"):
        title = _text(item, "title")
        if not title:
            continue
        src_el = item.find("source")
        items.append(NewsItem(
            title=title,
            link=_text(item, "link"),
            published=_text(item, "pubDate"),
            source=(src_el.text if src_el is not None and src_el.text else "google_news"),
        ))
        if len(items) >= limit:
            break
    feed.items = items
    if not items:
        feed.error = "no_items"
    return feed


def _text(parent, tag: str) -> str:
    el = parent.find(tag)
    return el.text.strip() if el is not None and el.text else ""
