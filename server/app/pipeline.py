"""End-to-end lightweight poll pipeline: scrape -> enrich -> verify -> dedup -> AI -> store."""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import httpx

from app.ai import AiRouter, is_sikkim_relevant
from app.cache import FeedCache
from app.config import AppConfig, SourceConfig
from app.db import Database
from app.dedup import canonical_url, find_duplicate_match, within_window
from app.media import clean_image_url, verify_remote_image
from app.models import CATEGORY_TEMPLATES, RawItem, Story
from app.scraper import enrich_article_meta, fetch_source, to_iso_utc

logger = logging.getLogger("sikkim_daily.pipeline")


def make_story_id(url: str, title: str) -> str:
    seed = f"{canonical_url(url) or url}|{title.lower().strip()}"
    return "sd-" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:10]


class Pipeline:
    def __init__(self, cfg: AppConfig, db: Database, cache: FeedCache, ai: AiRouter | None = None):
        self.cfg = cfg
        self.db = db
        self.cache = cache
        self.ai = ai or AiRouter()
        self._poll_lock = threading.Lock()
        self.last_run_at: str = ""
        self.last_summary: dict[str, Any] = {}
        self.running: bool = False

    def _process_source(self, source: SourceConfig) -> tuple[str, int, int, str]:
        if source.adapter in {"meta_facebook", "meta_instagram"}:
            import os

            if not os.environ.get("META_RADAR_TOKEN", "").strip():
                return "skipped", 0, 0, "META_RADAR_TOKEN not set"

        added = 0
        found = 0
        try:
            with httpx.Client(follow_redirects=True) as client:
                raw_items = fetch_source(client, source)
                found = len(raw_items)
                if not raw_items:
                    return "ok", 0, 0, ""

                recent = self.db.recent_for_dedup(limit=120)
                now_iso = to_iso_utc()
                for item in raw_items:
                    if not within_window(item.published_at, now_iso, self.cfg.lookback_hours):
                        continue
                    if not is_sikkim_relevant(item.title, item.excerpt, self.cfg):
                        continue

                    # Fast pre-dedup by URL/title before spending HTTP calls or AI tokens
                    prelim_match, score, reason = find_duplicate_match(
                        candidate_title=item.title,
                        candidate_url=item.url,
                        candidate_district=item.default_district,
                        candidate_published=item.published_at,
                        existing_stories=recent,
                        window_hours=self.cfg.dedup_window_hours,
                    )
                    if prelim_match:
                        if reason == "similar_headline" and score < 0.85:
                            relation = self.ai.check_duplicate(client, item.title, prelim_match, self.cfg)
                        else:
                            relation = "same"
                        if relation == "same":
                            self.db.add_corroboration(
                                prelim_match["id"],
                                source.name,
                                is_official=(source.trust_tier == "official"),
                                img_url=clean_image_url(item.image_url, item.url),
                            )
                            continue
                        # "update" or "different" falls through to create a fresh card!

                    # Enrich article metadata & clean/verify image
                    if self.cfg.enrich_articles:
                        item = enrich_article_meta(client, item)

                    if item.item_kind != "fb_embed":
                        item.image_url = clean_image_url(item.image_url, item.url)
                        if self.cfg.verify_images and item.image_url:
                            if not verify_remote_image(client, item.image_url):
                                item.image_url = ""

                    analysis = self.ai.analyze_story(client, item, self.cfg)
                    story_id = make_story_id(item.url, analysis.headline)
                    if self.db.get_story(story_id):
                        continue

                    status = "published" if self.cfg.auto_publish_default else "draft"
                    story = Story(
                        id=story_id,
                        source=item.item_kind,
                        category=analysis.category,
                        template=CATEGORY_TEMPLATES.get(analysis.category, "update_yellow"),
                        district=analysis.district,
                        published_at=item.published_at,
                        headline=analysis.headline,
                        summary=analysis.summary,
                        img_url="" if item.item_kind == "fb_embed" else item.image_url,
                        media_url=item.media_url if item.item_kind == "fb_embed" else "",
                        credit=item.credit or source.name,
                        article_url=item.url,
                        source_id=source.id,
                        source_names=[source.name],
                        priority=analysis.priority,
                        highlight_words=analysis.highlight_words,
                        unconfirmed=analysis.unconfirmed,
                        status=status,
                        used_ai=analysis.used_ai,
                        ai_model=analysis.ai_model,
                    )
                    self.db.upsert_story(story)
                    recent.insert(
                        0,
                        {
                            "id": story.id,
                            "headline": story.headline,
                            "district": story.district,
                            "published_at": story.published_at,
                            "article_url": story.article_url,
                            "media_url": story.media_url,
                            "source_names": story.source_names,
                            "img_url": story.img_url,
                        },
                    )
                    added += 1
            return "ok", found, added, ""
        except Exception as exc:
            logger.warning("source %s failed: %s", source.id, exc)
            return "error", found, added, f"{type(exc).__name__}: {exc}"

    def run_once(self) -> dict[str, Any]:
        if not self._poll_lock.acquire(blocking=False):
            return {"status": "already_running"}
        self.running = True
        started = time.time()
        total_found = 0
        total_added = 0
        errors = 0
        enabled = [s for s in self.cfg.sources if s.enabled]
        try:
            with ThreadPoolExecutor(max_workers=self.cfg.max_concurrency) as pool:
                futures = {pool.submit(self._process_source, src): src for src in enabled}
                for fut in as_completed(futures):
                    src = futures[fut]
                    status, found, added, err = fut.result()
                    total_found += found
                    total_added += added
                    if status == "error":
                        errors += 1
                    self.db.record_source_health(src.id, src.name, src.adapter, status, err, found, added)
            if total_added:
                self.cache.invalidate()
            self.last_run_at = to_iso_utc()
            self.last_summary = {
                "sources_checked": len(enabled),
                "found": total_found,
                "added": total_added,
                "errors": errors,
                "duration_seconds": round(time.time() - started, 2),
                "finished_at": self.last_run_at,
            }
            return self.last_summary
        finally:
            self.running = False
            self._poll_lock.release()
