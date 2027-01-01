"""Smart image & social-link hygiene.

Rules enforced here:
- Never store raw expiring fbcdn.net / cdninstagram.com CDN image URLs.
- Public Facebook / Instagram post links become source="fb_embed" with media_url.
- YouTube links resolve to stable i.ytimg.com poster thumbnails (no expiry).
- Block non-HTTP(S) schemes and private/loopback hosts to prevent SSRF.
- Verify remote images using lightweight HEAD / range requests (no full downloads).
"""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import parse_qs, urlsplit

import httpx

EXPIRING_CDN_HOSTS = (
    "fbcdn.net",
    "cdninstagram.com",
    "fbsbx.com",
    "lookaside.fbsbx.com",
)
SOCIAL_EMBED_HOSTS = (
    "facebook.com",
    "www.facebook.com",
    "m.facebook.com",
    "fb.watch",
    "instagram.com",
    "www.instagram.com",
)
YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
USER_AGENT = "SikkimDailyBot/1.0 (+https://thesikkimdaily.in)"


def is_safe_public_url(url: str) -> bool:
    """Allow only public http(s) URLs (blocks localhost, private IPs, file/js schemes)."""
    if not url:
        return False
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return False
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        return False
    host = parts.hostname.lower().rstrip(".")
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    except ValueError:
        pass  # hostname, not literal IP
    return True


def sanitize_url(url: str | None) -> str:
    if not url:
        return ""
    cleaned = url.strip()
    return cleaned if is_safe_public_url(cleaned) else ""


def is_expiring_cdn_url(url: str) -> bool:
    """Detect signed Meta CDN URLs whose `oe` tokens expire in hours/days."""
    if not url:
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if any(host == d or host.endswith("." + d) for d in EXPIRING_CDN_HOSTS):
        return True
    qs = parse_qs(parts.query)
    if "oe" in qs and ("oh" in qs or "ccb" in qs):
        return True
    return False


def is_social_post_url(url: str) -> bool:
    if not url:
        return False
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    return any(host == d or host.endswith("." + d) for d in SOCIAL_EMBED_HOSTS)


def extract_youtube_id(url: str) -> str:
    """Extract an 11-char YouTube video ID from watch, youtu.be, shorts, or embed URLs."""
    if not url:
        return ""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    host = (parts.hostname or "").lower()
    path = parts.path or ""
    candidate = ""
    if host in {"youtu.be", "www.youtu.be"}:
        candidate = path.strip("/").split("/")[0]
    elif host.endswith("youtube.com"):
        if path == "/watch":
            candidate = parse_qs(parts.query).get("v", [""])[0]
        elif path.startswith(("/shorts/", "/embed/", "/live/")):
            segments = [s for s in path.split("/") if s]
            candidate = segments[1] if len(segments) >= 2 else ""
    return candidate if YOUTUBE_ID_RE.match(candidate) else ""


def youtube_thumbnail_url(url: str) -> str:
    vid = extract_youtube_id(url)
    return f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if vid else ""


def clean_image_url(url: str | None, article_url: str = "") -> str:
    """Return a stable, safe image URL — or empty string so the app uses bundled art."""
    yt_thumb = youtube_thumbnail_url(article_url)
    if yt_thumb:
        return yt_thumb
    safe = sanitize_url(url)
    if not safe:
        return ""
    if is_expiring_cdn_url(safe):
        return ""
    return safe


def verify_remote_image(client: httpx.Client, url: str, timeout: float = 5.0) -> bool:
    """Lightweight reachability/type check without downloading full image bodies."""
    if not url or not is_safe_public_url(url) or is_expiring_cdn_url(url):
        return False
    headers = {"User-Agent": USER_AGENT, "Range": "bytes=0-1023"}
    try:
        resp = client.head(url, headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=timeout)
        if resp.status_code in {403, 405}:
            resp = client.get(url, headers=headers, follow_redirects=True, timeout=timeout)
        if resp.status_code not in {200, 206}:
            return False
        ctype = (resp.headers.get("content-type") or "").lower()
        return ctype.startswith("image/")
    except httpx.HTTPError:
        return False
