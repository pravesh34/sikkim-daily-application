"""Lightweight multi-source news scraper for Sikkim.

Supports:
- RSS / Atom feeds via feedparser
- YouTube channel RSS feeds (resolving stable i.ytimg.com thumbnails)
- Sikkim HTML listing pages via BeautifulSoup (stdlib html.parser — no lxml C bloat)
- Optional Meta Graph public Instagram/Facebook feeds (stored as fb_embed media_url)
- Article metadata enrichment (og:image, og:description, canonical URL)
"""

from __future__ import annotations

import html
import os
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit

import feedparser
import httpx
from bs4 import BeautifulSoup

from app.config import SourceConfig
from app.media import (
    USER_AGENT,
    clean_image_url,
    is_safe_public_url,
    is_social_post_url,
    sanitize_url,
    youtube_thumbnail_url,
)
from app.models import RawItem

META_GRAPH_VERSION = "v22.0"
TAG_RE = re.compile(r"<[^>]+>")


def strip_html(value: str) -> str:
    if not value:
        return ""
    text = TAG_RE.sub(" ", value)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def to_iso_utc(raw_date: str = "", parsed_struct=None) -> str:
    if parsed_struct is not None:
        try:
            return datetime(*parsed_struct[:6], tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
        except (TypeError, ValueError):
            pass
    if raw_date:
        try:
            dt = parsedate_to_datetime(raw_date)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        except (TypeError, ValueError):
            pass
        try:
            dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        except ValueError:
            pass
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _extract_entry_image(entry) -> str:
    for key in ("media_content", "media_thumbnail"):
        items = entry.get(key) or []
        if isinstance(items, list):
            for media in items:
                if isinstance(media, dict) and media.get("url"):
                    cleaned = clean_image_url(media["url"])
                    if cleaned:
                        return cleaned
    for enc in entry.get("enclosures") or []:
        if isinstance(enc, dict) and str(enc.get("type") or "").startswith("image/"):
            cleaned = clean_image_url(enc.get("href") or enc.get("url"))
            if cleaned:
                return cleaned
    raw_summary = entry.get("summary") or ""
    if "<img" in raw_summary.lower():
        soup = BeautifulSoup(raw_summary, "html.parser")
        img = soup.find("img", src=True)
        if img:
            return clean_image_url(img["src"])
    return ""


def parse_rss_bytes(content: bytes, source: SourceConfig, is_youtube: bool = False) -> list[RawItem]:
    parsed = feedparser.parse(content)
    items: list[RawItem] = []
    for entry in (parsed.entries or [])[:25]:
        link = sanitize_url(entry.get("link") or "")
        title = strip_html(entry.get("title") or "")
        if not title or not link:
            continue
        excerpt = strip_html(entry.get("summary") or entry.get("description") or "")[:600]
        published = to_iso_utc(
            str(entry.get("published") or entry.get("updated") or ""),
            entry.get("published_parsed") or entry.get("updated_parsed"),
        )
        img = youtube_thumbnail_url(link) if is_youtube else _extract_entry_image(entry)
        if not img:
            img = clean_image_url("", link)

        kind = "fb_embed" if is_social_post_url(link) else "image"
        items.append(
            RawItem(
                source_id=source.id,
                source_name=source.name,
                trust_tier=source.trust_tier,
                url=link,
                title=title,
                excerpt=excerpt,
                published_at=published,
                image_url="" if kind == "fb_embed" else img,
                media_url=link if kind == "fb_embed" else "",
                item_kind=kind,
                credit=f"{source.name} · YouTube" if is_youtube else source.name,
                default_category=source.default_category,
                default_district=source.default_district,
            )
        )
    return items


def parse_html_listing(html_text: str, source: SourceConfig) -> list[RawItem]:
    soup = BeautifulSoup(html_text, "html.parser")
    selector = source.selector or "article a[href], h2 a[href], h3 a[href]"
    anchors = soup.select(selector)
    if not anchors:
        anchors = soup.select("a[href]")

    seen: set[str] = set()
    items: list[RawItem] = []
    base_host = (urlsplit(source.endpoint).hostname or "").lower()
    for a in anchors:
        href = a.get("href") or ""
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        full_url = sanitize_url(urljoin(source.endpoint, href))
        if not full_url or full_url in seen:
            continue
        text = strip_html(a.get_text(" ", strip=True))
        # Filter nav links & short noise
        if len(text) < 22 or len(text) > 220:
            continue
        if full_url.lower().endswith((".css", ".js", ".zip", ".jpg", ".png", ".svg")):
            continue
        host = (urlsplit(full_url).hostname or "").lower()
        if base_host and host and base_host not in host and host not in base_host:
            continue
        seen.add(full_url)
        items.append(
            RawItem(
                source_id=source.id,
                source_name=source.name,
                trust_tier=source.trust_tier,
                url=full_url,
                title=text,
                excerpt="",
                published_at=to_iso_utc(),
                image_url="",
                item_kind="image",
                credit=source.name,
                default_category=source.default_category,
                default_district=source.default_district,
            )
        )
        if len(items) >= 20:
            break
    return items


def enrich_article_meta(client: httpx.Client, item: RawItem, timeout: float = 8.0) -> RawItem:
    """Fetch lightweight OpenGraph tags to grab a clean image, canonical URL, and summary."""
    if item.item_kind == "fb_embed" or not is_safe_public_url(item.url):
        return item
    if "youtube.com" in item.url or "youtu.be" in item.url:
        item.image_url = item.image_url or youtube_thumbnail_url(item.url)
        return item
    if item.image_url and len(item.excerpt) >= 80:
        return item
    try:
        resp = client.get(
            item.url,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
            follow_redirects=True,
            timeout=timeout,
        )
        if resp.status_code != 200:
            return item
        ctype = (resp.headers.get("content-type") or "").lower()
        if "html" not in ctype:
            return item
        # Inspect only first ~96 KB to keep Render RAM tiny
        snippet = resp.text[:98304]
    except httpx.HTTPError:
        return item

    soup = BeautifulSoup(snippet, "html.parser")

    def meta_val(*names: str) -> str:
        for name in names:
            tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
            if tag and tag.get("content"):
                return strip_html(str(tag["content"]))
        return ""

    if not item.image_url:
        og_img = meta_val("og:image", "twitter:image", "twitter:image:src")
        if og_img:
            candidate = urljoin(str(resp.url), og_img)
            cleaned = clean_image_url(candidate, item.url)
            if cleaned:
                item.image_url = cleaned

    if len(item.excerpt) < 60:
        og_desc = meta_val("og:description", "description", "twitter:description")
        if len(og_desc) > len(item.excerpt):
            item.excerpt = og_desc[:600]

    pub_meta = meta_val("article:published_time", "pubdate", "datePublished")
    if pub_meta:
        item.published_at = to_iso_utc(pub_meta)

    return item


def fetch_meta_source(client: httpx.Client, source: SourceConfig) -> list[RawItem]:
    """Optional Meta Graph public post reader. Stores permalink as fb_embed (never raw fbcdn URL)."""
    token = os.environ.get("META_RADAR_TOKEN", "").strip()
    if not token:
        return []
    items: list[RawItem] = []

    if source.adapter == "meta_facebook" and source.page_handle:
        page_id = os.environ.get(f"META_PAGE_ID_{source.id.upper()}", source.page_handle)
        url = f"https://graph.facebook.com/{META_GRAPH_VERSION}/{page_id}/posts"
        params = {"fields": "message,created_time,permalink_url", "limit": 15, "access_token": token}
        resp = client.get(url, params=params, timeout=source.timeout_seconds)
        resp.raise_for_status()
        for post in (resp.json().get("data") or []):
            msg = strip_html(post.get("message") or "")
            link = sanitize_url(post.get("permalink_url") or "")
            if not msg or not link:
                continue
            first_line = msg.split(".")[0][:120].strip() or msg[:120]
            items.append(
                RawItem(
                    source_id=source.id,
                    source_name=source.name,
                    trust_tier=source.trust_tier,
                    url=link,
                    title=first_line,
                    excerpt=msg[:600],
                    published_at=to_iso_utc(post.get("created_time") or ""),
                    image_url="",
                    media_url=link,
                    item_kind="fb_embed",
                    credit=f"Public Facebook post · {source.name}",
                )
            )
    elif source.adapter == "meta_instagram" and source.ig_username:
        ig_user_id = os.environ.get("META_IG_USER_ID", "").strip()
        if not ig_user_id:
            return []
        url = f"https://graph.facebook.com/{META_GRAPH_VERSION}/{ig_user_id}"
        fields = f"business_discovery.username({source.ig_username}){{media.limit(15){{caption,timestamp,permalink}}}}"
        resp = client.get(url, params={"fields": fields, "access_token": token}, timeout=source.timeout_seconds)
        resp.raise_for_status()
        media = ((resp.json().get("business_discovery") or {}).get("media") or {}).get("data") or []
        for post in media:
            cap = strip_html(post.get("caption") or "")
            link = sanitize_url(post.get("permalink") or "")
            if not cap or not link:
                continue
            first_line = cap.split(".")[0][:120].strip() or cap[:120]
            items.append(
                RawItem(
                    source_id=source.id,
                    source_name=source.name,
                    trust_tier=source.trust_tier,
                    url=link,
                    title=first_line,
                    excerpt=cap[:600],
                    published_at=to_iso_utc(post.get("timestamp") or ""),
                    image_url="",
                    media_url=link,
                    item_kind="fb_embed",
                    credit=f"Public Instagram post · {source.name}",
                )
            )
    return items


def fetch_source(client: httpx.Client, source: SourceConfig) -> list[RawItem]:
    if source.adapter in {"meta_facebook", "meta_instagram"}:
        return fetch_meta_source(client, source)

    if not is_safe_public_url(source.endpoint):
        raise ValueError(f"Unsafe source URL: {source.endpoint}")

    resp = client.get(
        source.endpoint,
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        timeout=source.timeout_seconds,
    )
    resp.raise_for_status()

    if source.adapter == "rss":
        return parse_rss_bytes(resp.content, source, is_youtube=False)
    if source.adapter == "youtube_rss":
        return parse_rss_bytes(resp.content, source, is_youtube=True)
    if source.adapter == "html":
        return parse_html_listing(resp.text, source)
    raise ValueError(f"Unsupported adapter: {source.adapter}")
