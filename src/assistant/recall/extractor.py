"""事件落库工具：把结构化输出产生的事件草稿解析时间、去重后写入 EventStore。

设计要点：
- 时间解析：把 when_hint 解析成 (start, end, precision) 区间，承认时间常常不精确。
  - 精确描述（X月X日X点）→ minute；只有日期 → day；只有时段（昨晚/今天中午）→ hour；
    只有周 → week；只有月/季/年 → month/season/year；完全无法判断 → unknown。
  - 区间起点同时写入 occurred_at 作为排序/检索锚点，兼容旧代码。
- 去重：与近期同标题事件比对，重复则跳过。
- 单条失败不打断：异常由调用方兜底，不影响其它条目。

主链路：主 Agent 一次模型调用输出 TurnOutput(reply, events)，
Conversation.run_turn() 调 save_drafts() 落库。
"""

from __future__ import annotations

import calendar
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from assistant.models import Event, EventDraft
from assistant.recall.sqlite_store import SQLiteEventStore

Precision = Literal["minute", "hour", "day", "week", "month", "season", "year", "unknown"]

# 时段窗口：(关键词, 展示名, 起始小时, 结束小时[不含])。
# 用于"昨晚/今天中午/昨天下午"这类只说到某个半天的情况，精度记为 hour。
_PERIOD_TABLE: tuple[tuple[tuple[str, ...], str, int, int], ...] = (
    (("凌晨", "半夜", "深夜"), "凌晨", 0, 5),
    (("早上", "早晨", "清晨", "一早", "一大早", "今早", "今晨"), "早上", 5, 9),
    (("上午",), "上午", 9, 12),
    (("中午", "正午", "晌午"), "中午", 12, 14),
    (("下午",), "下午", 14, 18),
    (("傍晚", "黄昏"), "傍晚", 18, 20),
    (("晚上", "晚间", "夜里", "夜晚", "昨晚", "今晚", "昨夜", "今夜"), "晚上", 18, 24),
)

# 从正文里找时间词：先找"哪一天"，再找"哪个时段"，拼成 resolve_range 能吃的 hint。
_DAY_HINT_RE = re.compile(
    r"大前天|前天|前日|昨天|昨日|昨晚|昨夜|今天|今日|今晚|今夜|今早|今晨"
    r"|上周|上星期|上个星期|这周|本周"
)
_PERIOD_HINT_RE = re.compile("|".join(w for words, *_ in _PERIOD_TABLE for w in words))


@dataclass(frozen=True)
class TimeRange:
    """事件发生时间的不确定区间。start/end 为 None 表示完全未知。"""

    start: datetime | None
    end: datetime | None
    precision: Precision


def _day_window(day: datetime) -> TimeRange:
    start = day.replace(hour=0, minute=0, second=0, microsecond=0)
    return TimeRange(start, start + timedelta(days=1) - timedelta(microseconds=1), "day")


def _week_window(day: datetime) -> TimeRange:
    monday = (day - timedelta(days=day.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    sunday_end = monday + timedelta(days=7) - timedelta(microseconds=1)
    return TimeRange(monday, sunday_end, "week")


def _month_window(year: int, month: int, tz) -> TimeRange:
    start = datetime(year, month, 1, tzinfo=tz)
    if month == 12:
        end = datetime(year + 1, 1, 1, tzinfo=tz)
    else:
        end = datetime(year, month + 1, 1, tzinfo=tz)
    return TimeRange(start, end - timedelta(microseconds=1), "month")


def _year_window(year: int, tz) -> TimeRange:
    start = datetime(year, 1, 1, tzinfo=tz)
    end = datetime(year + 1, 1, 1, tzinfo=tz)
    return TimeRange(start, end - timedelta(microseconds=1), "year")


def _season_window(year: int, season: str, tz) -> TimeRange:
    spans = {"春": (3, 5), "夏": (6, 8), "秋": (9, 11), "冬": (12, 2)}
    start_m, end_m = spans[season]
    start = datetime(year, start_m, 1, tzinfo=tz)
    end_year = year + 1 if end_m < start_m else year
    if end_m == 12:
        end = datetime(end_year, 12, 31, 23, 59, 59, 999999, tzinfo=tz)
    else:
        end = datetime(end_year, end_m, calendar.monthrange(end_year, end_m)[1],
                       23, 59, 59, 999999, tzinfo=tz)
    return TimeRange(start, end, "season")


def app_tz():
    """应用时区：默认 Asia/Shanghai，可用 ASSISTANT_TZ 覆盖。

    服务器系统时区常是 UTC，直接用 datetime.now().astimezone() 会让「昨天/昨晚」
    的日界落在 UTC 零点，和用户实际所在的日期差 8 小时。时间的"本地"含义必须以这里为准。
    """
    name = (os.getenv("ASSISTANT_TZ") or "Asia/Shanghai").strip()
    try:
        return ZoneInfo(name)
    except Exception:  # 时区库缺失时退回系统时区，不阻断落库
        return datetime.now().astimezone().tzinfo


def _find_period(hint: str) -> tuple[str, int, int] | None:
    """识别"上午/中午/昨晚"这类时段词；同一句里有多个时按表顺序取最靠前的语义。"""
    for words, label, start_h, end_h in _PERIOD_TABLE:
        if any(w in hint for w in words):
            return label, start_h, end_h
    return None


def _period_window(day: datetime, period: tuple[str, int, int]) -> TimeRange:
    """把某一天的时段词收窄成小时级区间，精度记为 hour。"""
    _, start_h, end_h = period
    start = day.replace(hour=start_h, minute=0, second=0, microsecond=0)
    if end_h >= 24:
        # 到当天 24:00，即次日零点减 1 微秒
        end = start.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1) - timedelta(microseconds=1)
    else:
        end = start.replace(hour=end_h) - timedelta(microseconds=1)
    return TimeRange(start, end, "hour")


def _narrow(day: datetime, period: tuple[str, int, int] | None) -> TimeRange:
    """有具体日期：带时段就收窄到时段，否则给整天。"""
    return _period_window(day, period) if period else _day_window(day)


def resolve_range(hint: str, now: datetime | None = None) -> TimeRange:
    """把相对/模糊时间描述解析成区间；无法判断时返回 unknown（start/end 为 None）。

    按"尽量推断宽范围"处理：只要能认出年/季/月/周/日/时段中的任一级，就给出对应区间；
    完全认不出才标记为 unknown，绝不回退成"现在"而伪造精确度。
    """
    base = now or datetime.now(app_tz())
    hint = (hint or "").strip()
    if not hint:
        return TimeRange(None, None, "unknown")

    tz = base.tzinfo
    period = _find_period(hint)

    m = re.search(r"(\d{4})年", hint)
    year = int(m.group(1)) if m else None
    if "去年" in hint:
        year = base.year - 1 if year is None else year
    elif "前年" in hint:
        year = base.year - 2 if year is None else year
    elif "明年" in hint:
        year = base.year + 1 if year is None else year
    elif "今年" in hint:
        year = base.year if year is None else year

    season = next((s for s in ("春", "夏", "秋", "冬") if s in hint), None)
    if season and year is not None:
        return _season_window(year, season, tz)

    # 先认"X月X日"，再认"X月"：否则"3月5日"会被整月吞掉
    m = re.search(r"(\d{1,2})月(\d{1,2})[日号]", hint)
    if m:
        try:
            day = datetime(year or base.year, int(m.group(1)), int(m.group(2)), tzinfo=tz)
        except ValueError:
            day = None
        if day is not None:
            return _narrow(day, period)

    m = re.search(r"(\d{1,2})月", hint)
    if m:
        month = int(m.group(1))
        if 1 <= month <= 12:
            return _month_window(year or base.year, month, tz)

    if "上个月" in hint or "上月" in hint:
        first = base.replace(day=1)
        prev = first - timedelta(days=1)
        return _month_window(prev.year, prev.month, tz)

    if year is not None:
        return _year_window(year, tz)
    m = re.search(r"(\d+|[一二三四五六七八九十两])年前", hint)
    if m:
        n = _cn_num(m.group(1))
        if n:
            return _year_window(base.year - n, tz)

    # 周级：上周 / N周前
    if "上周" in hint or "上星期" in hint or "上个星期" in hint:
        weekdays = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
        wd = next((v for k, v in weekdays.items() if k in hint), None)
        if wd is not None:
            this_monday = base - timedelta(days=base.weekday())
            return _narrow(this_monday - timedelta(weeks=1) + timedelta(days=wd), period)
        return _week_window(base - timedelta(weeks=1))
    m = re.search(r"(\d+|[一二三四五六七八九十两])周前", hint)
    if m:
        n = _cn_num(m.group(1))
        if n:
            return _week_window(base - timedelta(weeks=n))

    # 日级：大前天 / 前天 / 昨天 / N天前
    if "大前天" in hint:
        return _narrow(base - timedelta(days=3), period)
    if "前天" in hint or "前日" in hint:
        return _narrow(base - timedelta(days=2), period)
    if "昨天" in hint or "昨日" in hint or "昨晚" in hint or "昨夜" in hint:
        return _narrow(base - timedelta(days=1), period)
    m = re.search(r"(\d+|[一二三四五六七八九十两])天前", hint)
    if m:
        n = _cn_num(m.group(1))
        if n:
            return _narrow(base - timedelta(days=n), period)

    today_words = ("今天", "今日", "今晚", "今夜", "今早", "今晨", "本日")
    if any(w in hint for w in today_words):
        return _narrow(base, period)
    if "刚刚" in hint or "现在" in hint or "这会儿" in hint or "方才" in hint:
        return TimeRange(base, base, "minute")

    # 只有时段、没有日期：视为最近一次该时段（若今天这个时段还没到，就算昨天）
    if period is not None:
        span = _period_window(base, period)
        if span.start > base:
            return _period_window(base - timedelta(days=1), period)
        return span

    return TimeRange(None, None, "unknown")


def resolve_when(hint: str, now: datetime | None = None) -> datetime:
    """兼容旧接口：返回区间起点；未知时返回 now。新代码请用 resolve_range。"""
    base = now or datetime.now(app_tz())
    span = resolve_range(hint, base)
    return span.start or base


def extract_time_hint(text: str) -> str:
    """从正文里找时间词，拼成 resolve_range 能解析的 hint（找不到返回空串）。

    用于历史记录重算：这些记录落库时没有 when_hint，时间只能从标题/正文里认。
    """
    text = (text or "").strip()
    if not text:
        return ""
    day = _DAY_HINT_RE.search(text)
    period = _PERIOD_HINT_RE.search(text)
    # "昨晚/今早"这类词本身已含时段，避免拼成"昨晚晚上"
    if day and period and period.group(0) in day.group(0):
        period = None
    hint = (day.group(0) if day else "") + (period.group(0) if period else "")
    return hint


def save_drafts(
    drafts: list[EventDraft],
    store: SQLiteEventStore,
    *,
    dedup_hours: int = 24,
    now: datetime | None = None,
) -> list[Event]:
    """把事件草稿解析时间、去重后落库，返回真正保存的事件。

    空标题与重复标题自动跳过；整体异常由调用方兜底。
    """
    # 不传 now 时用应用时区取当前时刻：服务器 UTC 时区下「今天」才不会算错
    base = now or datetime.now(app_tz())
    saved: list[Event] = []
    for draft in drafts:
        if not draft.title or not draft.title.strip():
            continue
        if store.similar_exists(draft.title, within_hours=dedup_hours):
            continue
        span = resolve_range(draft.when_hint, base)
        event = Event(
            id="",
            occurred_at=span.start or base,  # 锚点：未知时退化成记录时刻
            occurred_start=span.start,
            occurred_end=span.end,
            occurred_precision=span.precision,
            recorded_at=base,
            source="dialogue",
            type=draft.type or "experience",
            title=draft.title.strip(),
            content=draft.content or draft.title,
            tags=draft.tags[:8],
            entities=draft.entities[:8],
            mood=draft.mood,
            importance=max(0.0, min(1.0, draft.importance)),
        )
        store.add(event)
        saved.append(event)
    return saved


def _cn_num(text: str) -> int | None:
    mapping = {
        "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
        "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
    }
    if text.isdigit():
        return int(text)
    return mapping.get(text)
