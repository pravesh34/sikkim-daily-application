"""Pre-built in-memory gzipped JSON & ETag cache so reader requests cost near-zero CPU."""

from __future__ import annotations

import gzip
import hashlib
import json
import threading
from dataclasses import dataclass

from app.config import AppConfig
from app.db import Database, utc_now


@dataclass(frozen=True)
class CachedPayload:
    version: int
    raw: bytes
    gz: bytes
    etag: str


class FeedCache:
    def __init__(self, db: Database, cfg: AppConfig):
        self.db = db
        self.cfg = cfg
        self._lock = threading.RLock()
        self._feed: CachedPayload | None = None
        self._meta: CachedPayload | None = None

    @staticmethod
    def _pack(version: int, obj) -> CachedPayload:
        raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        gz = gzip.compress(raw, compresslevel=6)
        digest = hashlib.sha256(raw).hexdigest()[:16]
        return CachedPayload(version=version, raw=raw, gz=gz, etag=f'"{version}-{digest}"')

    def invalidate(self) -> None:
        with self._lock:
            self._feed = None
            self._meta = None

    def get_feed(self) -> CachedPayload:
        current_v = self.db.feed_version()
        with self._lock:
            if self._feed and self._feed.version == current_v:
                return self._feed
            stories = self.db.list_stories(status="published", limit=self.cfg.feed_limit)
            payload = [s.to_reader_dict() for s in stories]
            self._feed = self._pack(current_v, payload)
            return self._feed

    def get_meta(self) -> CachedPayload:
        current_v = self.db.feed_version()
        with self._lock:
            if self._meta and self._meta.version == current_v:
                return self._meta
            stories = self.db.list_stories(status="published", limit=1)
            meta = {
                "version": current_v,
                "updated_at": stories[0].updated_at if stories else utc_now(),
                "breaking_banner": self.db.get_state("breaking_banner", ""),
                "min_app_version": self.cfg.min_app_version,
                "published_count": self.db.counts().get("published", 0),
            }
            self._meta = self._pack(current_v, meta)
            return self._meta
