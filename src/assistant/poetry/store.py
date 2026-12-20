"""诗词收藏存储：独立的 poetry.db，不碰 events.db / metrics.db。

只存用户收藏（poem_id + 收藏时间），诗词正文来自内置库，不入库。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path


class PoetryStore:
    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._path = str(db_path)
        self._init()

    def _connect(self) -> sqlite3.Connection:
        c = sqlite3.connect(self._path)
        c.row_factory = sqlite3.Row
        return c

    def _init(self) -> None:
        with self._connect() as c:
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS favorites (
                    poem_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL
                )
                """
            )

    def add(self, poem_id: str) -> bool:
        with self._connect() as c:
            cur = c.execute(
                "INSERT OR IGNORE INTO favorites(poem_id, created_at) VALUES (?, ?)",
                (poem_id, datetime.now(timezone.utc).isoformat()),
            )
            return cur.rowcount > 0

    def remove(self, poem_id: str) -> bool:
        with self._connect() as c:
            cur = c.execute("DELETE FROM favorites WHERE poem_id = ?", (poem_id,))
            return cur.rowcount > 0

    def has(self, poem_id: str) -> bool:
        with self._connect() as c:
            return c.execute(
                "SELECT 1 FROM favorites WHERE poem_id = ?", (poem_id,)
            ).fetchone() is not None

    def all_ids(self) -> list[str]:
        with self._connect() as c:
            rows = c.execute(
                "SELECT poem_id FROM favorites ORDER BY created_at DESC"
            ).fetchall()
            return [r["poem_id"] for r in rows]
