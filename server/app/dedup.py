"""URL canonicalization, fuzzy headline matching, and incident corroboration."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "ref",
    "source",
    "si",
    "oc",
}
STOP_WORDS = {
    "a", "an", "the", "in", "on", "at", "of", "for", "to", "and", "or", "is", "are",
    "was", "were", "be", "by", "as", "with", "from", "after", "over", "into", "this",
    "that", "it", "its", "says", "said", "sikkim", "news", "update", "report", "latest",
}


def canonical_url(url: str) -> str:
    """Normalize article URLs so tracking parameters never create duplicate stories."""
    if not url:
        return ""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return url.strip()
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        return ""
    host = parts.hostname.lower()
    if host.startswith("www."):
        host = host[4:]
    path = re.sub(r"/{2,}", "/", parts.path or "/").rstrip("/") or "/"
    kept = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if k.lower() not in TRACKING_PARAMS
    ]
    kept.sort()
    query = urlencode(kept)
    return urlunsplit(("https", host, path, query, ""))


def normalize_text(text: str) -> str:
    cleaned = re.sub(r"[^\w\s]", " ", (text or "").lower(), flags=re.UNICODE)
    return re.sub(r"\s+", " ", cleaned).strip()


def content_tokens(text: str) -> set[str]:
    tokens = normalize_text(text).split()
    return {t for t in tokens if len(t) > 1 and t not in STOP_WORDS}


def headline_similarity(a: str, b: str) -> float:
    """Blend token Jaccard + word-bigram overlap for fast, accurate dedup."""
    ta, tb = content_tokens(a), content_tokens(b)
    if not ta or not tb:
        return 0.0
    if ta == tb:
        return 1.0
    jaccard = len(ta & tb) / len(ta | tb)

    wa = [w for w in normalize_text(a).split() if w not in STOP_WORDS]
    wb = [w for w in normalize_text(b).split() if w not in STOP_WORDS]
    if len(wa) >= 2 and len(wb) >= 2:
        ba = set(zip(wa, wa[1:]))
        bb = set(zip(wb, wb[1:]))
        bigram = len(ba & bb) / len(ba | bb)
    else:
        bigram = jaccard

    # Slight boost when one headline contains most tokens of the other
    contain = len(ta & tb) / min(len(ta), len(tb))
    return round(max(jaccard, 0.55 * jaccard + 0.25 * bigram + 0.20 * contain), 4)


def parse_iso_utc(value: str) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def within_window(iso_a: str, iso_b: str, window_hours: int) -> bool:
    da, db = parse_iso_utc(iso_a), parse_iso_utc(iso_b)
    if not da or not db:
        return True
    return abs((da - db).total_seconds()) <= window_hours * 3600


def find_duplicate_match(
    candidate_title: str,
    candidate_url: str,
    candidate_district: str,
    candidate_published: str,
    existing_stories: list[dict],
    window_hours: int = 36,
) -> tuple[dict | None, float, str]:
    """Return (matched_story, score, reason) for exact URL or fuzzy headline match."""
    cand_canon = canonical_url(candidate_url)
    best: dict | None = None
    best_score = 0.0
    reason = ""

    for story in existing_stories:
        if cand_canon and canonical_url(story.get("article_url", "")) == cand_canon:
            return story, 1.0, "same_url"
        if cand_canon and canonical_url(story.get("media_url", "")) == cand_canon:
            return story, 1.0, "same_media_url"
        if not within_window(candidate_published, story.get("published_at", ""), window_hours):
            continue
        score = headline_similarity(candidate_title, story.get("headline", ""))
        # Boost slightly when both refer to the same non-generic district
        sd = (story.get("district") or "").lower()
        cd = (candidate_district or "").lower()
        if cd and cd == sd and cd != "sikkim" and score >= 0.48:
            score = min(1.0, score + 0.08)
        if score > best_score:
            best_score = score
            best = story
            reason = "similar_headline"

    if best and best_score >= 0.62:
        return best, best_score, reason
    return None, best_score, ""
