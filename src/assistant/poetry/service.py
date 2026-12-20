"""诗词业务服务：每日一首、检索、飞花令、收藏。"""
from __future__ import annotations

import re
from datetime import date, datetime, timezone

from .poems_data import POEMS
from .store import PoetryStore

# 原文里用于检索/飞花令的字符集（去掉标点）
_PUNCT = re.compile(r"[，。！？、；：\s·]")


def _clean(content: str) -> str:
    return _PUNCT.sub("", content)


class PoetryService:
    def __init__(self, store: PoetryStore) -> None:
        self._store = store
        self._by_id = {p["id"]: p for p in POEMS}

    def get(self, poem_id: str) -> dict | None:
        p = self._by_id.get(poem_id)
        if p is None:
            return None
        return {**p, "favorited": self._store.has(poem_id)}

    def daily(self, on: date | None = None) -> dict:
        """按日期确定性选一首（同一天所有终端看到同一首，换天自动更新）。"""
        day = on or datetime.now(timezone.utc).date()
        idx = day.toordinal() % len(POEMS)
        poem = POEMS[idx]
        return {**poem, "favorited": self._store.has(poem["id"])}

    def search(
        self,
        q: str = "",
        author: str = "",
        dynasty: str = "",
    ) -> list[dict]:
        """按关键词（标题/正文/标签）、作者、朝代检索。"""
        q = (q or "").strip()
        author = (author or "").strip()
        dynasty = (dynasty or "").strip()
        out = []
        for p in POEMS:
            if author and author not in p["author"]:
                continue
            if dynasty and dynasty != p["dynasty"]:
                continue
            if q:
                hay = f"{p['title']}{p['content']}{p['author']}{''.join(p['tags'])}"
                if q not in hay:
                    continue
            out.append(self._brief(p))
        return out

    def feihualing(self, char: str) -> list[dict]:
        """飞花令：找出正文里含指定字的诗词，返回含该字的句子。"""
        char = (char or "").strip()
        if len(char) != 1:
            return []
        out = []
        for p in POEMS:
            # 按标点切句，找含该字的句子
            sentences = [s for s in re.split(r"[，。！？、；：]", p["content"]) if s]
            hits = [s for s in sentences if char in s]
            if hits:
                out.append({
                    "id": p["id"],
                    "title": p["title"],
                    "author": p["author"],
                    "dynasty": p["dynasty"],
                    "lines": hits,
                })
        return out

    def favorite(self, poem_id: str) -> bool:
        if poem_id not in self._by_id:
            return False
        return self._store.add(poem_id)

    def unfavorite(self, poem_id: str) -> bool:
        return self._store.remove(poem_id)

    def favorites(self) -> list[dict]:
        return [self._brief(self._by_id[pid]) for pid in self._store.all_ids()
                if pid in self._by_id]

    def authors(self) -> list[str]:
        return sorted({p["author"] for p in POEMS})

    def dynasties(self) -> list[str]:
        order = ["唐", "宋", "元", "明", "清"]
        present = {p["dynasty"] for p in POEMS}
        return [d for d in order if d in present]

    def _brief(self, p: dict) -> dict:
        return {
            "id": p["id"],
            "title": p["title"],
            "author": p["author"],
            "dynasty": p["dynasty"],
            "content": p["content"],
            "tags": p["tags"],
            "favorited": self._store.has(p["id"]),
        }
