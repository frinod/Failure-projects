"""
app/news/regulatory.py
======================
Regulatory & exchange announcement aggregation (NSE / BSE / SEBI).

These are official disclosures -- corporate actions, board outcomes, regulatory
orders -- which carry more weight than general news. We fetch them via public
RSS/Atom feeds (no API key) using the same stdlib parser as sources.py.

Honesty note
------------
  Public regulatory RSS endpoints change and are sometimes rate-limited or
  geo-restricted. Every source is attempted independently and failures are
  swallowed per-source (a dead feed never breaks the others). If all fail, the
  result is simply empty -- the news engine degrades to general news only.

  Source URLs are configurable via PT_REGULATORY_FEEDS (comma-separated) so you
  can point at the current official endpoints without a code change.
"""
from __future__ import annotations

import logging
import os
from typing import List

from app.news.sources import NewsFeed, NewsItem, _text

logger = logging.getLogger(__name__)

# Default regulatory/announcement RSS feeds. Override via PT_REGULATORY_FEEDS.
# (Google News topic queries are used as a resilient proxy for official
#  announcements, since direct NSE/SEBI RSS is often geo/rate restricted.)
_DEFAULT_FEEDS = [
    # name|url
    "SEBI|https://news.google.com/rss/search?q=SEBI+order+OR+circular+when:7d&hl=en-IN&gl=IN&ceid=IN:en",
    "NSE|https://news.google.com/rss/search?q=NSE+announcement+OR+corporate+action+when:7d&hl=en-IN&gl=IN&ceid=IN:en",
    "BSE|https://news.google.com/rss/search?q=BSE+filing+OR+board+meeting+when:7d&hl=en-IN&gl=IN&ceid=IN:en",
]


def _configured_feeds() -> List[tuple]:
    env = os.getenv("PT_REGULATORY_FEEDS", "").strip()
    raw = [p for p in env.split(",") if p.strip()] if env else _DEFAULT_FEEDS
    out = []
    for entry in raw:
        if "|" in entry:
            name, url = entry.split("|", 1)
            out.append((name.strip(), url.strip()))
    return out


def fetch_regulatory(symbol: str, limit: int = 10, timeout_s: float = 10.0) -> NewsFeed:
    """
    Fetch regulatory/announcement items relevant to a symbol. Combines a
    symbol-specific query with the general regulatory feeds. Never raises.
    """
    from xml.etree import ElementTree as ET

    import httpx

    clean = symbol.replace(".NS", "").replace(".BO", "").strip()
    feed = NewsFeed(symbol=symbol, source="regulatory")
    items: List[NewsItem] = []

    # Symbol-specific regulatory query first, then the general feeds.
    import urllib.parse
    q = urllib.parse.quote_plus(f"{clean} SEBI OR NSE OR BSE filing OR announcement")
    feeds = [("ANN", f"https://news.google.com/rss/search?q={q}+when:7d&hl=en-IN&gl=IN&ceid=IN:en")]
    feeds += _configured_feeds()

    for name, url in feeds:
        try:
            resp = httpx.get(url, timeout=timeout_s,
                             headers={"User-Agent": "paper_trader/0.1 (+research)"})
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
        except Exception as exc:  # noqa: BLE001 - per-source failure is fine
            logger.debug("regulatory feed %s failed: %s", name, exc)
            continue
        for item in root.iter("item"):
            title = _text(item, "title")
            if not title:
                continue
            items.append(NewsItem(title=title, link=_text(item, "link"),
                                  published=_text(item, "pubDate"), source=name))
            if len(items) >= limit:
                break
        if len(items) >= limit:
            break

    # Dedupe by title.
    seen = set()
    unique = []
    for it in items:
        if it.title not in seen:
            seen.add(it.title)
            unique.append(it)
    feed.items = unique
    if not unique:
        feed.error = "no_regulatory_items"
    return feed
