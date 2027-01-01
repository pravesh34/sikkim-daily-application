"""Integration tests for HTTP server, gzip/ETag caching, public feed, and admin auth."""

import threading
import time
from pathlib import Path

import httpx
import pytest

from app.ai import AiRouter
from app.cache import FeedCache
from app.config import load_config
from app.db import Database
from app.pipeline import Pipeline
from app.server import AppContext, create_server


@pytest.fixture()
def live_server(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "test-admin-secret-99")
    cfg = load_config()
    cfg.db_path = tmp_path / "test.db"
    db = Database(cfg.db_path)
    cache = FeedCache(db, cfg)
    pipeline = Pipeline(cfg, db, cache, ai=AiRouter(chain=[]))
    ctx = AppContext(cfg, db, cache, pipeline)
    srv = create_server(ctx, host="127.0.0.1", port=0)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        srv.shutdown()
        srv.server_close()


def test_public_endpoints_and_admin_lifecycle(live_server: str):
    with httpx.Client(base_url=live_server, timeout=10.0) as c:
        assert c.get("/health").json()["ok"] is True
        assert c.get("/version").status_code == 200
        assert c.get("/api/admin/dashboard").status_code == 401
        assert c.post("/api/admin/login", json={"password": "wrong"}).status_code == 401

        login = c.post("/api/admin/login", json={"password": "test-admin-secret-99"})
        assert login.status_code == 200
        token = login.json()["token"]
        auth = {"Authorization": f"Bearer {token}"}

        # Create a draft (must NOT appear in public feed)
        draft = c.post(
            "/api/admin/stories",
            headers=auth,
            json={
                "headline": "Draft road advisory in Mangan",
                "category": "Roads",
                "district": "Mangan",
                "status": "draft",
            },
        )
        assert draft.status_code == 201
        draft_id = draft.json()["id"]
        assert c.get("/api/feed.json").json() == []

        # Publish the draft
        pub = c.patch(f"/api/admin/stories/{draft_id}", headers=auth, json={"status": "published", "pinned": True})
        assert pub.status_code == 200

        # Create a Facebook embed card (must strip img_url and keep media_url)
        fb = c.post(
            "/api/admin/stories",
            headers=auth,
            json={
                "source": "fb_embed",
                "headline": "Official video clip from Gangtok",
                "category": "Update",
                "district": "Gangtok",
                "media_url": "https://www.facebook.com/facebook/posts/10153231379946729",
                "img_url": "https://scontent.xx.fbcdn.net/bad.jpg",
                "status": "published",
            },
        )
        assert fb.status_code == 201
        assert "img_url" not in {k for k in ["img_url"] if fb.json().get("img_url")}
        assert fb.json()["source"] == "fb_embed"

        # Check ETag & 304 Not Modified on /api/feed.json
        feed_res = c.get("/api/feed.json", headers={"Accept-Encoding": "gzip"})
        assert feed_res.status_code == 200
        etag = feed_res.headers.get("etag")
        assert etag
        items = feed_res.json()
        assert len(items) == 2
        assert items[0]["id"] == draft_id  # pinned first
        assert c.get("/api/feed.json", headers={"If-None-Match": etag}).status_code == 304

        # Category filter
        roads = c.get("/api/feed.json?category=Roads").json()
        assert len(roads) == 1 and roads[0]["district"] == "Mangan"

        # Breaking banner reflects in /api/meta.json
        assert c.post("/api/admin/banner", headers=auth, json={"text": "NH-10 closed near Sevoke"}).status_code == 200
        meta = c.get("/api/meta.json").json()
        assert meta["breaking_banner"] == "NH-10 closed near Sevoke"
        assert meta["published_count"] == 2

        # Delete story
        assert c.delete(f"/api/admin/stories/{draft_id}", headers=auth).status_code == 200
        assert len(c.get("/api/feed.json").json()) == 1
