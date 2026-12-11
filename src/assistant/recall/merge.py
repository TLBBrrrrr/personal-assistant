"""事件合并：判断新抽出的事件是否是对已有档案的补充，而非一件新事。

纯 Python 实现，不调用模型、不额外消耗 token。评分由两部分组成：
- 文本相似度：标题与正文的字符 bigram Jaccard + 标签重合，适配中文（无需分词库）。
- 时间靠近程度：以「新事件发生时间」与「候选事件发生时间」的差距加权，
  越近得分越高；发生时间未知时用 recorded_at 兜底。

确认环节用规则判定用户的确认词，避免把「是/对」再送进模型。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from assistant.models import Event, EventDraft
from assistant.recall.extractor import resolve_range
from assistant.recall.sqlite_store import SQLiteEventStore

DEFAULT_THRESHOLD = 0.34

_CONFIRM = ("是", "对", "嗯", "好", "确认", "补充", "追加", "yes", "y", "ok", "行", "可以")
_DENY = ("不", "别", "取消", "新建", "另记", "新的", "no", "n")


def parse_confirmation(text: str) -> bool | None:
    """判定用户对「是否补充」追问的回答：True 确认 / False 否认 / None 无法判定。"""
    t = re.sub(r"[\s，。！？、,.!?~～]+", "", (text or "").lower())
    if not t:
        return None
    # 否认优先：'不是' 含 '是'，必须先排除
    if any(t.startswith(w) for w in _DENY):
        return False
    if any(t.startswith(w) for w in _CONFIRM):
        return True
    return None


@dataclass(frozen=True)
class SimilarMatch:
    event: Event
    score: float
    text_sim: float
    time_factor: float


def _norm(text: str) -> str:
    return re.sub(r"[\s，。！？、；：,.!?;:()（）\[\]【】\"'“”]+", "", (text or "").lower())


def _bigrams(text: str) -> set[str]:
    s = _norm(text)
    if not s:
        return set()
    if len(s) == 1:
        return {s}
    return {s[i : i + 2] for i in range(len(s) - 1)}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def text_similarity(draft: EventDraft, event: Event) -> float:
    """标题+正文的字符 bigram 相似度，标签重合额外加权。"""
    title_sim = _jaccard(_bigrams(draft.title), _bigrams(event.title))
    body_sim = _jaccard(
        _bigrams(f"{draft.title}{draft.content}"),
        _bigrams(f"{event.title}{event.content}"),
    )
    tag_sim = _jaccard(set(draft.tags), set(event.tags))
    return min(1.0, max(title_sim, body_sim * 0.9) + tag_sim * 0.15)


def time_factor(new_at: datetime, old_at: datetime) -> float:
    """时间越近权重越高；差距按天计，跨年仍有低权重。"""
    days = abs((new_at.date() - old_at.date()).days)
    if days <= 1:
        return 1.0
    if days <= 3:
        return 0.9
    if days <= 7:
        return 0.75
    if days <= 30:
        return 0.55
    if days <= 90:
        return 0.35
    return 0.2


def _anchor(event: Event, now: datetime) -> datetime:
    return event.occurred_start or event.occurred_at or event.recorded_at or now


def find_similar(
    draft: EventDraft,
    store: SQLiteEventStore,
    *,
    now: datetime | None = None,
    threshold: float = DEFAULT_THRESHOLD,
) -> SimilarMatch | None:
    """在全库找与草稿最像的一条；得分过阈值才返回。"""
    if not draft.title or not draft.title.strip():
        return None
    base = now or datetime.now().astimezone()
    span = resolve_range(draft.when_hint, base)
    new_at = span.start or base
    best: SimilarMatch | None = None
    for event in store.all_events():
        sim = text_similarity(draft, event)
        if sim <= 0:
            continue
        factor = time_factor(new_at, _anchor(event, base))
        score = sim * factor
        if best is None or score > best.score:
            best = SimilarMatch(event, score, sim, factor)
    if best is not None and best.score >= threshold:
        return best
    return None


# ---------- 确认词规则判定 ----------

CONFIRM_WORDS = {
    "是", "对", "嗯", "好的", "好", "确认", "确定", "没错", "是的", "对的",
    "可以", "行", "补充", "追加", "就它", "没错", "yes", "y", "ok", "okay",
}
DENY_WORDS = {
    "不", "不用", "不是", "不要", "不用了", "算了", "取消", "新开", "新建",
    "另开", "当新的", "按新的", "别", "no", "n", "否", "不要合并", "不合并",
}


def is_confirm(text: str) -> bool | None:
    """规则判定确认词。True=确认追加，False=否定（按新事件），None=无法判定。"""
    t = _norm(text)
    if not t:
        return None
    if t in DENY_WORDS:
        return False
    if t in CONFIRM_WORDS:
        return True
    # 常见带语气词的短确认/否定
    if t in {"是的", "对的", "嗯嗯", "嗯呢", "好吧", "确认吧", "补充吧", "追加吧", "可以啊"}:
        return True
    if t.startswith(("是的", "对的", "确认", "补充", "追加")) and len(t) <= 8:
        return True
    if t.startswith(("不用", "不要", "不是", "算了", "别合并")) and len(t) <= 8:
        return False
    return None
