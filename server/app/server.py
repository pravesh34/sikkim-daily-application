"""Lightweight stdlib HTTP server for The Sikkim Daily API & mobile /admin panel."""

from __future__ import annotations

import gzip
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import uuid
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from app.cache import FeedCache
from app.config import AppConfig
from app.db import Database, utc_now
from app.media import clean_image_url, is_social_post_url, sanitize_url
from app.models import CATEGORIES, CATEGORY_TEMPLATES, DISTRICTS, Story, default_highlight_words
from app.pipeline import Pipeline

ADMIN_HTML_PATH = Path(__file__).with_name("admin.html")
COOKIE_NAME = "sd_admin_session"
SESSION_TTL = 30 * 24 * 3600
MAX_BODY_BYTES = 128 * 1024
MAX_FAILED_LOGINS = 20
FAILED_WINDOW = 15 * 60


class SessionManager:
    def __init__(self, password: str):
        self.password = password
        self._lock = threading.Lock()
        self._sessions: dict[str, float] = {}
        self._failed_times: list[float] = []

    def is_configured(self) -> bool:
        return len(self.password) >= 8

    def is_rate_limited(self) -> bool:
        now = time.time()
        with self._lock:
            self._failed_times = [t for t in self._failed_times if now - t < FAILED_WINDOW]
            return len(self._failed_times) >= MAX_FAILED_LOGINS

    def verify_password(self, candidate: str) -> str | None:
        if not self.is_configured() or self.is_rate_limited():
            return None
        ok = hmac.compare_digest(
            hashlib.sha256(candidate.encode("utf-8")).digest(),
            hashlib.sha256(self.password.encode("utf-8")).digest(),
        )
        if not ok:
            with self._lock:
                self._failed_times.append(time.time())
            return None
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._sessions[token] = time.time() + SESSION_TTL
        return token

    def is_valid(self, token: str) -> bool:
        if not token or not self.is_configured():
            return False
        now = time.time()
        with self._lock:
            exp = self._sessions.get(token)
            if not exp or exp < now:
                self._sessions.pop(token, None)
                return False
            return True

    def revoke(self, token: str) -> None:
        with self._lock:
            self._sessions.pop(token, None)


class AppContext:
    def __init__(self, cfg: AppConfig, db: Database, cache: FeedCache, pipeline: Pipeline):
        self.cfg = cfg
        self.db = db
        self.cache = cache
        self.pipeline = pipeline
        self.sessions = SessionManager(os.environ.get("ADMIN_PASSWORD", "").strip())
        self.started_at = utc_now()
        self.admin_html = ADMIN_HTML_PATH.read_bytes() if ADMIN_HTML_PATH.exists() else b"<h1>Admin</h1>"


def build_handler(ctx: AppContext):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args) -> None:  # keep logs clean & quiet
            return

        def _common_headers(self, cors: bool = False) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
            if cors:
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Headers", "If-None-Match, Content-Type")
                self.send_header("Access-Control-Expose-Headers", "ETag")

        def _send_bytes(
            self,
            status: int,
            body: bytes,
            content_type: str,
            etag: str = "",
            cache_control: str = "no-store",
            cors: bool = False,
            gzipped: bool = False,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            self._common_headers(cors=cors)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", cache_control)
            if etag:
                self.send_header("ETag", etag)
            if gzipped:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _send_json(
            self,
            status: int,
            obj: Any,
            cache_control: str = "no-store",
            cors: bool = False,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            accept = (self.headers.get("Accept-Encoding") or "").lower()
            if "gzip" in accept and len(raw) > 512:
                self._send_bytes(
                    status,
                    gzip.compress(raw, compresslevel=6),
                    "application/json; charset=utf-8",
                    cache_control=cache_control,
                    cors=cors,
                    gzipped=True,
                    extra_headers=extra_headers,
                )
            else:
                self._send_bytes(
                    status,
                    raw,
                    "application/json; charset=utf-8",
                    cache_control=cache_control,
                    cors=cors,
                    extra_headers=extra_headers,
                )

        def _send_cached(self, payload, cache_control: str) -> None:
            inm = (self.headers.get("If-None-Match") or "").strip()
            if inm and inm == payload.etag:
                self.send_response(304)
                self._common_headers(cors=True)
                self.send_header("ETag", payload.etag)
                self.send_header("Cache-Control", cache_control)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            accept = (self.headers.get("Accept-Encoding") or "").lower()
            use_gz = "gzip" in accept
            self._send_bytes(
                200,
                payload.gz if use_gz else payload.raw,
                "application/json; charset=utf-8",
                etag=payload.etag,
                cache_control=cache_control,
                cors=True,
                gzipped=use_gz,
            )

        def _read_json(self) -> dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                raise ValueError("Invalid Content-Length")
            if length < 0 or length > MAX_BODY_BYTES:
                raise ValueError("Body too large")
            if length == 0:
                return {}
            data = self.rfile.read(length)
            parsed = json.loads(data.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("Expected JSON object")
            return parsed

        def _extract_token(self) -> str:
            auth = self.headers.get("Authorization") or ""
            if auth.lower().startswith("bearer "):
                return auth[7:].strip()
            raw_cookie = self.headers.get("Cookie") or ""
            if raw_cookie:
                cookie = SimpleCookie()
                try:
                    cookie.load(raw_cookie)
                except Exception:
                    return ""
                if COOKIE_NAME in cookie:
                    return cookie[COOKIE_NAME].value
            return ""

        def _require_admin(self) -> bool:
            if not ctx.sessions.is_configured():
                self._send_json(503, {"error": "ADMIN_PASSWORD is not configured (min 8 chars)."})
                return False
            if not ctx.sessions.is_valid(self._extract_token()):
                self._send_json(401, {"error": "Unauthorized"})
                return False
            return True

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self._common_headers(cors=True)
            self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_HEAD(self) -> None:
            self.do_GET()

        def do_GET(self) -> None:
            parts = urlsplit(self.path)
            path = parts.path.rstrip("/") or "/"
            qs = parse_qs(parts.query)

            if path == "/health":
                self._send_json(200, {"ok": True, "started_at": ctx.started_at, "feed_version": ctx.db.feed_version()})
                return
            if path == "/version":
                self._send_json(200, {"name": ctx.cfg.name, "version": ctx.cfg.version, "feed_version": ctx.db.feed_version()})
                return
            if path == "/api/meta.json":
                self._send_cached(ctx.cache.get_meta(), "public, max-age=30, s-maxage=60, stale-while-revalidate=120")
                return
            if path == "/api/feed.json":
                cat = (qs.get("category") or [""])[0].strip()
                dist = (qs.get("district") or [""])[0].strip()
                lim_raw = (qs.get("limit") or [""])[0].strip()
                if not (cat or dist or lim_raw):
                    self._send_cached(ctx.cache.get_feed(), "public, max-age=60, s-maxage=120, stale-while-revalidate=300")
                    return
                try:
                    limit = max(1, min(100, int(lim_raw))) if lim_raw else ctx.cfg.feed_limit
                except ValueError:
                    limit = ctx.cfg.feed_limit
                stories = ctx.db.list_stories(status="published", category=cat or None, district=dist or None, limit=limit)
                self._send_json(
                    200,
                    [s.to_reader_dict() for s in stories],
                    cache_control="public, max-age=60, s-maxage=120, stale-while-revalidate=300",
                    cors=True,
                )
                return
            if path.startswith("/api/stories/"):
                story_id = path.split("/", 3)[3]
                story = ctx.db.get_story(story_id)
                if not story or story.status != "published":
                    self._send_json(404, {"error": "Not found"}, cors=True)
                    return
                self._send_json(200, story.to_reader_dict(), cache_control="public, max-age=120", cors=True)
                return
            if path in {"/", "/admin"}:
                self._send_bytes(
                    200,
                    ctx.admin_html,
                    "text/html; charset=utf-8",
                    cache_control="no-store",
                    extra_headers={
                        "Content-Security-Policy": (
                            "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                            "style-src 'self' 'unsafe-inline'; img-src * data: blob:; connect-src 'self';"
                        )
                    },
                )
                return

            # Admin read routes
            if path == "/api/admin/dashboard":
                if not self._require_admin():
                    return
                self._send_json(
                    200,
                    {
                        "counts": ctx.db.counts(),
                        "feed_version": ctx.db.feed_version(),
                        "breaking_banner": ctx.db.get_state("breaking_banner", ""),
                        "last_run": ctx.pipeline.last_summary,
                        "running": ctx.pipeline.running,
                        "ai_providers": ctx.pipeline.ai.available_providers(),
                        "sources": ctx.db.list_source_health(),
                    },
                )
                return
            if path == "/api/admin/stories":
                if not self._require_admin():
                    return
                status = (qs.get("status") or [""])[0].strip() or None
                limit = int((qs.get("limit") or ["40"])[0]) if (qs.get("limit") or [""])[0].isdigit() else 40
                stories = ctx.db.list_stories(status=status, limit=limit)
                self._send_json(200, {"stories": [s.to_admin_dict() for s in stories]})
                return

            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            path = urlsplit(self.path).path.rstrip("/")
            if path == "/api/admin/login":
                if not ctx.sessions.is_configured():
                    self._send_json(503, {"error": "ADMIN_PASSWORD is not configured (min 8 chars)."})
                    return
                if ctx.sessions.is_rate_limited():
                    self._send_json(429, {"error": "Too many failed attempts. Try again later."})
                    return
                try:
                    body = self._read_json()
                except Exception:
                    self._send_json(400, {"error": "Invalid JSON"})
                    return
                token = ctx.sessions.verify_password(str(body.get("password") or ""))
                if not token:
                    self._send_json(401, {"error": "Wrong password"})
                    return
                cookie = f"{COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_TTL}"
                self._send_json(200, {"ok": True, "token": token}, extra_headers={"Set-Cookie": cookie})
                return

            if path == "/api/admin/logout":
                ctx.sessions.revoke(self._extract_token())
                cookie = f"{COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
                self._send_json(200, {"ok": True}, extra_headers={"Set-Cookie": cookie})
                return

            if not self._require_admin():
                return

            if path == "/api/admin/banner":
                try:
                    body = self._read_json()
                except Exception:
                    self._send_json(400, {"error": "Invalid JSON"})
                    return
                text = str(body.get("text") or "").strip()[:180]
                ctx.db.set_state("breaking_banner", text, bump_feed=True)
                ctx.cache.invalidate()
                self._send_json(200, {"ok": True, "breaking_banner": text})
                return

            if path == "/api/admin/poll":
                if ctx.pipeline.running:
                    self._send_json(200, {"status": "already_running"})
                    return
                threading.Thread(target=ctx.pipeline.run_once, name="manual-poll", daemon=True).start()
                self._send_json(202, {"status": "started"})
                return

            if path == "/api/admin/stories":
                try:
                    body = self._read_json()
                except Exception:
                    self._send_json(400, {"error": "Invalid JSON"})
                    return
                headline = str(body.get("headline") or "").strip()
                if not headline:
                    self._send_json(400, {"error": "Headline is required"})
                    return
                category = str(body.get("category") or "Update").strip().title()
                if category not in CATEGORIES:
                    category = "Update"
                district = str(body.get("district") or "Sikkim").strip().title()
                if district not in DISTRICTS:
                    district = "Sikkim"
                source = "fb_embed" if body.get("source") == "fb_embed" else "image"
                raw_media = sanitize_url(body.get("media_url") or "")
                raw_img = "" if source == "fb_embed" else clean_image_url(body.get("img_url") or "")
                if source == "image" and is_social_post_url(raw_media or body.get("img_url") or ""):
                    source = "fb_embed"
                    raw_media = sanitize_url(raw_media or body.get("img_url") or "")
                    raw_img = ""
                story = Story(
                    id="sd-" + uuid.uuid4().hex[:10],
                    source=source,
                    category=category,
                    template=CATEGORY_TEMPLATES.get(category, "update_yellow"),
                    district=district,
                    published_at=utc_now(),
                    headline=headline[:140],
                    summary=str(body.get("summary") or "").strip()[:240],
                    img_url=raw_img,
                    media_url=raw_media,
                    credit=str(body.get("credit") or "The Sikkim Daily").strip()[:80],
                    article_url=sanitize_url(body.get("article_url") or raw_media),
                    source_id="admin",
                    source_names=["The Sikkim Daily"],
                    priority=str(body.get("priority") or ("high" if category in {"Breaking", "Roads"} else "medium")),
                    highlight_words=int(body.get("highlight_words") or default_highlight_words(headline)),
                    unconfirmed=bool(body.get("unconfirmed", False)),
                    status="published" if body.get("status", "published") == "published" else "draft",
                    pinned=bool(body.get("pinned", False)),
                )
                ctx.db.upsert_story(story)
                ctx.cache.invalidate()
                self._send_json(201, story.to_admin_dict())
                return

            self._send_json(404, {"error": "Not found"})

        def do_PATCH(self) -> None:
            path = urlsplit(self.path).path.rstrip("/")
            if not path.startswith("/api/admin/stories/"):
                self._send_json(404, {"error": "Not found"})
                return
            if not self._require_admin():
                return
            story_id = path.split("/", 4)[4]
            try:
                body = self._read_json()
            except Exception:
                self._send_json(400, {"error": "Invalid JSON"})
                return
            if "img_url" in body:
                body["img_url"] = clean_image_url(str(body["img_url"] or ""))
            if "media_url" in body:
                body["media_url"] = sanitize_url(str(body["media_url"] or ""))
            updated = ctx.db.update_story_fields(story_id, body)
            if not updated:
                self._send_json(404, {"error": "Not found"})
                return
            ctx.cache.invalidate()
            self._send_json(200, updated.to_admin_dict())

        def do_DELETE(self) -> None:
            path = urlsplit(self.path).path.rstrip("/")
            if not path.startswith("/api/admin/stories/"):
                self._send_json(404, {"error": "Not found"})
                return
            if not self._require_admin():
                return
            story_id = path.split("/", 4)[4]
            deleted = ctx.db.delete_story(story_id)
            if not deleted:
                self._send_json(404, {"error": "Not found"})
                return
            ctx.cache.invalidate()
            self._send_json(200, {"ok": True})

    return Handler


def create_server(ctx: AppContext, host: str = "0.0.0.0", port: int = 10000) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), build_handler(ctx))
