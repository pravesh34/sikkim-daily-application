"""Data models for The Sikkim Daily backend."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CATEGORIES = ("Breaking", "Roads", "Weather", "Notice", "Update")
DISTRICTS = ("Gangtok", "Mangan", "Namchi", "Gyalshing", "Pakyong", "Soreng", "Sikkim")
PRIORITIES = ("high", "medium", "low")
STATUSES = ("draft", "published", "hidden")
CATEGORY_TEMPLATES = {
    "Breaking": "breaking_red",
    "Roads": "road_coral",
    "Weather": "weather_blue",
    "Notice": "notice_cream",
    "Update": "update_yellow",
}


def default_highlight_words(headline: str) -> int:
    """Opening words highlighted in yellow (#FFD84D), matching news-tool cards.py."""
    words = headline.split()
    if len(words) < 3:
        return 0
    return max(2, int(len(words) * 0.3 + 0.5))


@dataclass
class RawItem:
    source_id: str
    source_name: str
    trust_tier: str
    url: str
    title: str
    excerpt: str = ""
    published_at: str = ""
    image_url: str = ""
    media_url: str = ""
    item_kind: str = "image"  # "image" | "fb_embed"
    credit: str = ""
    default_category: str = ""
    default_district: str = ""
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class StoryAnalysis:
    headline: str
    summary: str
    category: str
    district: str
    priority: str
    highlight_words: int
    unconfirmed: bool
    used_ai: bool = False
    ai_model: str = ""


@dataclass
class Story:
    id: str
    source: str  # "image" | "fb_embed"
    category: str
    template: str
    district: str
    published_at: str
    headline: str
    summary: str = ""
    img_url: str = ""
    media_url: str = ""
    credit: str = ""
    article_url: str = ""
    source_id: str = ""
    source_names: list[str] = field(default_factory=list)
    priority: str = "medium"
    highlight_words: int = 0
    unconfirmed: bool = False
    status: str = "draft"  # "draft" | "published" | "hidden"
    pinned: bool = False
    used_ai: bool = False
    ai_model: str = ""
    created_at: str = ""
    updated_at: str = ""

    def to_reader_dict(self) -> dict[str, Any]:
        """Compact JSON payload consumed by the mobile reader app."""
        out: dict[str, Any] = {
            "id": self.id,
            "source": self.source,
            "category": self.category,
            "template": self.template or CATEGORY_TEMPLATES.get(self.category, "update_yellow"),
            "district": self.district,
            "published_at": self.published_at,
            "headline": self.headline,
            "summary": self.summary,
            "credit": self.credit,
            "highlight_words": self.highlight_words or default_highlight_words(self.headline),
            "unconfirmed": bool(self.unconfirmed),
        }
        if self.source == "fb_embed":
            out["media_url"] = self.media_url or self.article_url
        else:
            out["img_url"] = self.img_url
            if self.article_url:
                out["article_url"] = self.article_url
        if self.pinned:
            out["pinned"] = True
        return out

    def to_admin_dict(self) -> dict[str, Any]:
        """Full record returned to the password-protected /admin panel."""
        data = self.to_reader_dict()
        data.update(
            {
                "status": self.status,
                "priority": self.priority,
                "source_id": self.source_id,
                "source_names": self.source_names,
                "article_url": self.article_url,
                "img_url": self.img_url,
                "media_url": self.media_url,
                "used_ai": self.used_ai,
                "ai_model": self.ai_model,
                "pinned": self.pinned,
                "created_at": self.created_at,
                "updated_at": self.updated_at,
            }
        )
        return data
