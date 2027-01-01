"""Configuration loader combining config.yaml and environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

SERVER_ROOT = Path(__file__).resolve().parent.parent


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        return default


@dataclass
class SourceConfig:
    id: str
    name: str
    adapter: str
    endpoint: str
    enabled: bool = True
    trust_tier: str = "local_outlet"
    timeout_seconds: int = 12
    selector: str = ""
    default_category: str = ""
    default_district: str = ""
    page_handle: str = ""
    ig_username: str = ""


@dataclass
class AppConfig:
    name: str = "The Sikkim Daily API"
    version: str = "1.0.0"
    timezone: str = "Asia/Kolkata"
    db_path: Path = field(default_factory=lambda: SERVER_ROOT / "data" / "sikkim_daily.db")
    poll_interval_seconds: int = 300
    feed_limit: int = 50
    max_concurrency: int = 4
    dedup_window_hours: int = 36
    lookback_hours: int = 48
    enrich_articles: bool = True
    verify_images: bool = True
    enable_ai: bool = True
    ai_dedup_check: bool = True
    auto_publish_default: bool = False
    min_app_version: str = "1.0.0"
    keep_awake_enabled: bool = True
    sources: list[SourceConfig] = field(default_factory=list)
    required_any: list[str] = field(default_factory=list)
    districts: dict[str, list[str]] = field(default_factory=dict)
    categories: dict[str, list[str]] = field(default_factory=dict)


def load_config(path: Path | str | None = None) -> AppConfig:
    cfg_path = Path(path) if path else SERVER_ROOT / "config.yaml"
    raw: dict[str, Any] = {}
    if cfg_path.exists():
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}

    app_raw = raw.get("app") or {}
    rel_raw = raw.get("relevance") or {}

    db_env = os.environ.get("DB_PATH") or str(app_raw.get("db_path") or "data/sikkim_daily.db")
    db_path = Path(db_env)
    if not db_path.is_absolute():
        db_path = (cfg_path.parent / db_path).resolve()

    sources: list[SourceConfig] = []
    for entry in raw.get("sources") or []:
        if not isinstance(entry, dict) or not entry.get("id") or not entry.get("endpoint"):
            continue
        sources.append(
            SourceConfig(
                id=str(entry["id"]),
                name=str(entry.get("name") or entry["id"]),
                adapter=str(entry.get("adapter") or "rss"),
                endpoint=str(entry["endpoint"]),
                enabled=bool(entry.get("enabled", True)),
                trust_tier=str(entry.get("trust_tier") or "local_outlet"),
                timeout_seconds=int(entry.get("timeout_seconds") or 12),
                selector=str(entry.get("selector") or ""),
                default_category=str(entry.get("default_category") or ""),
                default_district=str(entry.get("default_district") or ""),
                page_handle=str(entry.get("page_handle") or ""),
                ig_username=str(entry.get("ig_username") or ""),
            )
        )

    return AppConfig(
        name=str(app_raw.get("name") or "The Sikkim Daily API"),
        version=str(app_raw.get("version") or "1.0.0"),
        timezone=str(app_raw.get("timezone") or "Asia/Kolkata"),
        db_path=db_path,
        poll_interval_seconds=_env_int(
            "POLL_INTERVAL_SECONDS", int(app_raw.get("poll_interval_seconds") or 300), minimum=60
        ),
        feed_limit=int(app_raw.get("feed_limit") or 50),
        max_concurrency=max(1, min(8, int(app_raw.get("max_concurrency") or 4))),
        dedup_window_hours=int(app_raw.get("dedup_window_hours") or 36),
        lookback_hours=int(app_raw.get("lookback_hours") or 48),
        enrich_articles=_env_bool("ENRICH_ARTICLES", bool(app_raw.get("enrich_articles", True))),
        verify_images=_env_bool("VERIFY_IMAGES", bool(app_raw.get("verify_images", True))),
        enable_ai=_env_bool("ENABLE_AI", bool(app_raw.get("enable_ai", True))),
        ai_dedup_check=_env_bool("AI_DEDUP_CHECK", bool(app_raw.get("ai_dedup_check", True))),
        auto_publish_default=_env_bool(
            "DEFAULT_AUTO_PUBLISH", bool(app_raw.get("auto_publish_default", False))
        ),
        min_app_version=os.environ.get("MIN_APP_VERSION") or "1.0.0",
        keep_awake_enabled=_env_bool("KEEP_AWAKE_ENABLED", True),
        sources=sources,
        required_any=[str(x).lower() for x in (rel_raw.get("required_any") or [])],
        districts={
            str(k): [str(v).lower() for v in (vals or [])]
            for k, vals in (rel_raw.get("districts") or {}).items()
        },
        categories={
            str(k): [str(v).lower() for v in (vals or [])]
            for k, vals in (rel_raw.get("categories") or {}).items()
        },
    )
