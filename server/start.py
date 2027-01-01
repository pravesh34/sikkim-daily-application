"""Render Free entrypoint for The Sikkim Daily lightweight backend.

Startup order:
1. Restore optional Telegram SQLite backup (only if DB is missing/empty).
2. Bind HTTP server on $PORT immediately so Render health checks pass fast.
3. Start optional keep-awake self-ping (Render Free sleeps after 15 min idle).
4. Start periodic background poll loop (scraping -> dedup -> AI -> cache rebuild).
5. On SIGTERM, save final Telegram backup snapshot and exit cleanly.
"""

from __future__ import annotations

import logging
import os
import signal
import threading
import time

import httpx

from app.ai import AiRouter
from app.backup import TelegramBackup
from app.cache import FeedCache
from app.config import load_config
from app.db import Database
from app.pipeline import Pipeline
from app.server import AppContext, create_server

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("sikkim_daily")

KEEP_AWAKE_SECONDS = 10 * 60


def _keep_awake_loop(url: str, stop: threading.Event) -> None:
    while not stop.wait(KEEP_AWAKE_SECONDS):
        try:
            with httpx.Client(timeout=20.0) as client:
                client.get(url)
        except Exception as exc:
            logger.info("keep-awake ping failed: %s", exc)


def _poll_loop(pipeline: Pipeline, interval: int, stop: threading.Event) -> None:
    # Run an initial scrape right after boot without blocking server readiness
    try:
        summary = pipeline.run_once()
        logger.info("initial poll: %s", summary)
    except Exception as exc:
        logger.warning("initial poll error: %s", exc)
    while not stop.wait(interval):
        try:
            summary = pipeline.run_once()
            logger.info("poll: %s", summary)
        except Exception as exc:
            logger.warning("poll error: %s", exc)


def main() -> None:
    cfg = load_config()
    stop = threading.Event()

    backup = TelegramBackup.from_env(cfg.db_path)
    if backup is not None:
        restored = backup.restore()
        logger.info("telegram backup restore: %s", "restored" if restored else "skipped/none")

    db = Database(cfg.db_path)
    cache = FeedCache(db, cfg)
    ai = AiRouter()
    pipeline = Pipeline(cfg, db, cache, ai=ai)
    ctx = AppContext(cfg, db, cache, pipeline)

    port = int(os.environ.get("PORT", "10000"))
    server = create_server(ctx, host="0.0.0.0", port=port)
    logger.info("The Sikkim Daily API listening on :%d", port)

    def _shutdown(_signum, _frame) -> None:
        logger.info("shutting down...")
        stop.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    if backup is not None:
        backup.start()

    public_url = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    if cfg.keep_awake_enabled and public_url:
        threading.Thread(
            target=_keep_awake_loop, args=(public_url + "/health", stop), name="keep-awake", daemon=True
        ).start()

    threading.Thread(
        target=_poll_loop, args=(pipeline, cfg.poll_interval_seconds, stop), name="poller", daemon=True
    ).start()

    try:
        server.serve_forever()
    finally:
        stop.set()
        if backup is not None:
            backup.stop()
            backup.save()
        server.server_close()


if __name__ == "__main__":
    main()
