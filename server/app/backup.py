"""Optional Telegram gzipped SQLite backup/restore (plain httpx, zero extra deps).

Render Free has an ephemeral disk. When TELEGRAM_BACKUP_ENABLED=true, this restores
the pinned `sikkim-daily-backup.db.gz` snapshot on startup (only if local DB is
missing/empty) and periodically updates that same pinned message while running.
"""

from __future__ import annotations

import gzip
import os
import shutil
import sqlite3
import tempfile
import threading
import time
from pathlib import Path

import httpx

BACKUP_FILENAME = "sikkim-daily-backup.db.gz"
BACKUP_INTERVAL_SECONDS = 10 * 60


class TelegramBackup:
    def __init__(self, db_path: Path, token: str, chat_id: str, interval: int = BACKUP_INTERVAL_SECONDS):
        self.db_path = Path(db_path)
        self.token = token
        self.chat_id = str(chat_id)
        self.interval = interval
        self.api_base = f"https://api.telegram.org/bot{token}"
        self.file_base = f"https://api.telegram.org/file/bot{token}"
        self._pinned_message_id: int | None = None
        self._paused = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @classmethod
    def from_env(cls, db_path: Path) -> TelegramBackup | None:
        enabled = os.environ.get("TELEGRAM_BACKUP_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"}
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        if not (enabled and token and chat_id):
            return None
        return cls(db_path=db_path, token=token, chat_id=chat_id)

    def _is_db_empty(self) -> bool:
        return (not self.db_path.exists()) or self.db_path.stat().st_size == 0

    def restore(self) -> bool:
        if not self._is_db_empty():
            return False
        for attempt in range(3):
            try:
                with httpx.Client(timeout=30.0) as client:
                    chat = client.get(f"{self.api_base}/getChat", params={"chat_id": self.chat_id}).json()
                    if not chat.get("ok"):
                        raise RuntimeError("getChat failed")
                    pinned = (chat.get("result") or {}).get("pinned_message")
                    if not pinned:
                        return False
                    doc = pinned.get("document") or {}
                    if doc.get("file_name") != BACKUP_FILENAME or not doc.get("file_id"):
                        return False
                    self._pinned_message_id = int(pinned["message_id"])

                    meta = client.get(f"{self.api_base}/getFile", params={"file_id": doc["file_id"]}).json()
                    file_path = (meta.get("result") or {}).get("file_path")
                    if not file_path:
                        raise RuntimeError("getFile missing path")
                    gz_bytes = client.get(f"{self.file_base}/{file_path}").content
                    raw_db = gzip.decompress(gz_bytes)

                    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
                        tmp.write(raw_db)
                        tmp_path = Path(tmp.name)
                    try:
                        # Sanity-check SQLite header/schema before moving into place
                        conn = sqlite3.connect(str(tmp_path))
                        conn.execute("PRAGMA integrity_check;").fetchone()
                        conn.close()
                        self.db_path.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(tmp_path), str(self.db_path))
                        return True
                    finally:
                        if tmp_path.exists():
                            tmp_path.unlink(missing_ok=True)
            except Exception:
                if attempt == 2:
                    self._paused = True
                    return False
                time.sleep(2)
        return False

    def save(self) -> bool:
        if self._paused or not self.db_path.exists() or self.db_path.stat().st_size == 0:
            return False
        tmp_db: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
                tmp_db = Path(tf.name)
            src = sqlite3.connect(str(self.db_path), timeout=15.0)
            src.execute(f"VACUUM INTO '{str(tmp_db).replace(chr(39), chr(39)*2)}'")
            src.close()
            gz_bytes = gzip.compress(tmp_db.read_bytes(), compresslevel=6)

            with httpx.Client(timeout=45.0) as client:
                if self._pinned_message_id:
                    files = {"media": (BACKUP_FILENAME, gz_bytes, "application/gzip")}
                    data = {
                        "chat_id": self.chat_id,
                        "message_id": str(self._pinned_message_id),
                        "media": f'{{"type":"document","media":"attach://{BACKUP_FILENAME}"}}',
                    }
                    # Use editMessageMedia with attached file field name
                    resp = client.post(
                        f"{self.api_base}/editMessageMedia",
                        data={
                            "chat_id": self.chat_id,
                            "message_id": str(self._pinned_message_id),
                            "media": '{"type":"document","media":"attach://backup"}',
                        },
                        files={"backup": (BACKUP_FILENAME, gz_bytes, "application/gzip")},
                    ).json()
                    if resp.get("ok"):
                        return True

                sent = client.post(
                    f"{self.api_base}/sendDocument",
                    data={"chat_id": self.chat_id, "caption": "Sikkim Daily DB backup"},
                    files={"document": (BACKUP_FILENAME, gz_bytes, "application/gzip")},
                ).json()
                if not sent.get("ok"):
                    return False
                msg_id = int(sent["result"]["message_id"])
                self._pinned_message_id = msg_id
                client.post(
                    f"{self.api_base}/pinChatMessage",
                    data={"chat_id": self.chat_id, "message_id": str(msg_id), "disable_notification": "true"},
                )
                return True
        except Exception:
            return False
        finally:
            if tmp_db and tmp_db.exists():
                tmp_db.unlink(missing_ok=True)

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            self.save()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="tg-backup", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
