"""SQLite (WAL) storage for stories, source health, breaking banner, and feed versioning."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.models import CATEGORY_TEMPLATES, Story


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS stories (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    category TEXT NOT NULL,
    template TEXT NOT NULL,
    district TEXT NOT NULL,
    published_at TEXT NOT NULL,
    headline TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    img_url TEXT NOT NULL DEFAULT '',
    media_url TEXT NOT NULL DEFAULT '',
    credit TEXT NOT NULL DEFAULT '',
    article_url TEXT NOT NULL DEFAULT '',
    source_id TEXT NOT NULL DEFAULT '',
    source_names TEXT NOT NULL DEFAULT '[]',
    priority TEXT NOT NULL DEFAULT 'medium',
    highlight_words INTEGER NOT NULL DEFAULT 0,
    unconfirmed INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'draft',
    pinned INTEGER NOT NULL DEFAULT 0,
    used_ai INTEGER NOT NULL DEFAULT 0,
    ai_model TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_stories_status_pub ON stories(status, pinned DESC, published_at DESC);
CREATE INDEX IF NOT EXISTS idx_stories_cat ON stories(category);
CREATE INDEX IF NOT EXISTS idx_stories_article_url ON stories(article_url);

CREATE TABLE IF NOT EXISTS source_health (
    source_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    adapter TEXT NOT NULL,
    last_checked TEXT NOT NULL DEFAULT '',
    last_status TEXT NOT NULL DEFAULT 'pending',
    last_error TEXT NOT NULL DEFAULT '',
    items_found INTEGER NOT NULL DEFAULT 0,
    items_added INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS app_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            conn.execute("INSERT OR IGNORE INTO app_state(key, value) VALUES('feed_version', '1')")
            conn.execute("INSERT OR IGNORE INTO app_state(key, value) VALUES('breaking_banner', '')")
            conn.commit()

    def _bump_version(self, conn: sqlite3.Connection) -> int:
        row = conn.execute("SELECT value FROM app_state WHERE key='feed_version'").fetchone()
        next_v = (int(row["value"]) if row else 1) + 1
        conn.execute(
            "INSERT OR REPLACE INTO app_state(key, value) VALUES('feed_version', ?)", (str(next_v),)
        )
        return next_v

    def get_state(self, key: str, default: str = "") -> str:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT value FROM app_state WHERE key=?", (key,)).fetchone()
            return str(row["value"]) if row else default

    def set_state(self, key: str, value: str, bump_feed: bool = False) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO app_state(key, value) VALUES(?, ?)", (key, value))
            if bump_feed:
                self._bump_version(conn)
            conn.commit()

    def feed_version(self) -> int:
        try:
            return int(self.get_state("feed_version", "1"))
        except ValueError:
            return 1

    @staticmethod
    def _row_to_story(row: sqlite3.Row) -> Story:
        try:
            names = json.loads(row["source_names"] or "[]")
            if not isinstance(names, list):
                names = []
        except json.JSONDecodeError:
            names = []
        return Story(
            id=row["id"],
            source=row["source"],
            category=row["category"],
            template=row["template"],
            district=row["district"],
            published_at=row["published_at"],
            headline=row["headline"],
            summary=row["summary"],
            img_url=row["img_url"],
            media_url=row["media_url"],
            credit=row["credit"],
            article_url=row["article_url"],
            source_id=row["source_id"],
            source_names=[str(n) for n in names],
            priority=row["priority"],
            highlight_words=int(row["highlight_words"] or 0),
            unconfirmed=bool(row["unconfirmed"]),
            status=row["status"],
            pinned=bool(row["pinned"]),
            used_ai=bool(row["used_ai"]),
            ai_model=row["ai_model"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def upsert_story(self, story: Story) -> Story:
        now = utc_now()
        story.created_at = story.created_at or now
        story.updated_at = now
        story.template = story.template or CATEGORY_TEMPLATES.get(story.category, "update_yellow")
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO stories (
                    id, source, category, template, district, published_at, headline, summary,
                    img_url, media_url, credit, article_url, source_id, source_names,
                    priority, highlight_words, unconfirmed, status, pinned,
                    used_ai, ai_model, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    source=excluded.source,
                    category=excluded.category,
                    template=excluded.template,
                    district=excluded.district,
                    published_at=excluded.published_at,
                    headline=excluded.headline,
                    summary=excluded.summary,
                    img_url=excluded.img_url,
                    media_url=excluded.media_url,
                    credit=excluded.credit,
                    article_url=excluded.article_url,
                    source_names=excluded.source_names,
                    priority=excluded.priority,
                    highlight_words=excluded.highlight_words,
                    unconfirmed=excluded.unconfirmed,
                    status=excluded.status,
                    pinned=excluded.pinned,
                    used_ai=excluded.used_ai,
                    ai_model=excluded.ai_model,
                    updated_at=excluded.updated_at
                """,
                (
                    story.id, story.source, story.category, story.template, story.district,
                    story.published_at, story.headline, story.summary, story.img_url,
                    story.media_url, story.credit, story.article_url, story.source_id,
                    json.dumps(story.source_names), story.priority, int(story.highlight_words),
                    int(story.unconfirmed), story.status, int(story.pinned),
                    int(story.used_ai), story.ai_model, story.created_at, story.updated_at,
                ),
            )
            self._bump_version(conn)
            conn.commit()
        return story

    def add_corroboration(self, story_id: str, source_name: str, is_official: bool, img_url: str = "") -> None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM stories WHERE id=?", (story_id,)).fetchone()
            if not row:
                return
            story = self._row_to_story(row)
            if source_name and source_name not in story.source_names:
                story.source_names.append(source_name)
            if is_official or len(story.source_names) >= 2:
                story.unconfirmed = False
            if img_url and not story.img_url and story.source != "fb_embed":
                story.img_url = img_url
            story.updated_at = utc_now()
            conn.execute(
                "UPDATE stories SET source_names=?, unconfirmed=?, img_url=?, updated_at=? WHERE id=?",
                (json.dumps(story.source_names), int(story.unconfirmed), story.img_url, story.updated_at, story_id),
            )
            self._bump_version(conn)
            conn.commit()

    def get_story(self, story_id: str) -> Story | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM stories WHERE id=?", (story_id,)).fetchone()
            return self._row_to_story(row) if row else None

    def list_stories(
        self,
        status: str | None = None,
        category: str | None = None,
        district: str | None = None,
        limit: int = 50,
    ) -> list[Story]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status=?")
            params.append(status)
        if category:
            clauses.append("LOWER(category)=LOWER(?)")
            params.append(category)
        if district:
            clauses.append("LOWER(district)=LOWER(?)")
            params.append(district)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM stories {where} ORDER BY pinned DESC, published_at DESC LIMIT ?"
        params.append(max(1, min(200, int(limit))))
        with self._lock, self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_story(r) for r in rows]

    def recent_for_dedup(self, limit: int = 120) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, headline, district, published_at, article_url, media_url, source_names, img_url "
                "FROM stories ORDER BY published_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def update_story_fields(self, story_id: str, patch: dict[str, Any]) -> Story | None:
        allowed = {
            "headline", "summary", "category", "template", "district",
            "img_url", "media_url", "credit", "status", "priority",
            "highlight_words", "unconfirmed", "pinned", "source",
        }
        story = self.get_story(story_id)
        if not story:
            return None
        for key, value in patch.items():
            if key not in allowed:
                continue
            if key in {"unconfirmed", "pinned"}:
                setattr(story, key, bool(value))
            elif key == "highlight_words":
                setattr(story, key, max(0, int(value or 0)))
            else:
                setattr(story, key, str(value))
        if "category" in patch and "template" not in patch:
            story.template = CATEGORY_TEMPLATES.get(story.category, "update_yellow")
        return self.upsert_story(story)

    def delete_story(self, story_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM stories WHERE id=?", (story_id,))
            if cur.rowcount:
                self._bump_version(conn)
                conn.commit()
                return True
            return False

    def record_source_health(
        self, source_id: str, name: str, adapter: str, status: str, error: str, found: int, added: int
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO source_health(source_id, name, adapter, last_checked, last_status, last_error, items_found, items_added)
                VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(source_id) DO UPDATE SET
                    name=excluded.name,
                    adapter=excluded.adapter,
                    last_checked=excluded.last_checked,
                    last_status=excluded.last_status,
                    last_error=excluded.last_error,
                    items_found=excluded.items_found,
                    items_added=excluded.items_added
                """,
                (source_id, name, adapter, utc_now(), status, error[:300], found, added),
            )
            conn.commit()

    def list_source_health(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM source_health ORDER BY name ASC").fetchall()
            return [dict(r) for r in rows]

    def counts(self) -> dict[str, int]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT status, COUNT(*) AS c FROM stories GROUP BY status").fetchall()
            out = {"draft": 0, "published": 0, "hidden": 0}
            for r in rows:
                out[str(r["status"])] = int(r["c"])
            return out

    def vacuum_into(self, target: Path) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(f"VACUUM INTO '{str(target).replace(chr(39), chr(39)*2)}'")
