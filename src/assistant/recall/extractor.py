"""事件落库工具：把结构化输出产生的事件草稿解析时间、去重后写入 EventStore。

设计要点：
- 时间解析：把 when_hint 解析成 (start, end, precision) 区间，承认时间常常不精确。
  - 精确描述（X月X日X点）→ minute；只有日期 → day；只有周 → week；
    只有月/季/年 → month/season/year；完全无法判断 → unknown。
  - 区间起点同时写入 occurred_at 作为排序/检索锚点，兼容旧代码。
- 去重：与近期同标题事件比对，重复则跳过。
- 单条失败不打断：异常由调用方兜底，不影响其它条目。

主链路：主 Agent 一次模型调用输出 TurnOutput(reply, events)，
Conversation.run_turn() 调 save_drafts() 落库。
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from assistant.models import Event, EventDraft
from assistant.recall.sqlite_store import SQLiteEventStore

Precision = Literal["minute", "day", "week", "month", "season", "year", "unknown"]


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


def resolve_range(hint: str, now: datetime | None = None) -> TimeRange:
    """把相对/模糊时间描述解析成区间；无法判断时返回 unknown（start/end 为 None）。

    按"尽量推断宽范围"处理：只要能认出年/季/月/周中的任一级，就给出对应区间；
    完全认不出才标记为 unknown，绝不回退成"现在"而伪造精确度。
    """
    base = now or datetime.now().astimezone()
    hint = (hint or "").strip()
    if not hint:
        return TimeRange(None, None, "unknown")

    tz = base.tzinfo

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
    if "上周" in hint or "上星期" in hint:
        weekdays = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
        wd = next((v for k, v in weekdays.items() if k in hint), None)
        if wd is not None:
            this_monday = base - timedelta(days=base.weekday())
            return _day_window(this_monday - timedelta(weeks=1) + timedelta(days=wd))
        return _week_window(base - timedelta(weeks=1))
    m = re.search(r"(\d+|[一二三四五六七八九十两])周前", hint)
    if m:
        n = _cn_num(m.group(1))
        if n:
            return _week_window(base - timedelta(weeks=n))

    # 日级：昨天 / 前天 / N天前 / X月X日
    if "大前天" in hint:
        return _day_window(base - timedelta(days=3))
    if "前天" in hint:
        return _day_window(base - timedelta(days=2))
    if "昨天" in hint or "昨日" in hint:
        return _day_window(base - timedelta(days=1))
    m = re.search(r"(\d+|[一二三四五六七八九十两])天前", hint)
    if m:
        n = _cn_num(m.group(1))
        if n:
            return _day_window(base - timedelta(days=n))
    m = re.search(r"(\d{1,2})月(\d{1,2})[日号]", hint)
    if m:
        try:
            return _day_window(datetime(base.year, int(m.group(1)), int(m.group(2)), tzinfo=tz))
        except ValueError:
            pass

    if "今天" in hint or "今日" in hint or "现在" in hint or "刚刚" in hint:
        return TimeRange(base, base, "minute")

    return TimeRange(None, None, "unknown")


def resolve_when(hint: str, now: datetime | None = None) -> datetime:
    """兼容旧接口：返回区间起点；未知时返回 now。新代码请用 resolve_range。"""
    base = now or datetime.now().astimezone()
    span = resolve_range(hint, base)
    return span.start or base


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
    base = now or datetime.now().astimezone()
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
