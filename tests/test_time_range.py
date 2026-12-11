"""事件时间区间测试：相对/模糊描述的精度解析、落库、旧库迁移。

全程离线，用临时库（tmp_path），不碰正式 data/。
"""

from __future__ import annotations

from datetime import datetime

from assistant.models import EventDraft
from assistant.recall import (
    SQLiteEventStore,
    app_tz,
    extract_time_hint,
    resolve_range,
    save_drafts,
)

NOW = datetime(2026, 12, 11, 15, 34)


def test_yesterday_is_day_precision():
    span = resolve_range("昨天", NOW)
    assert span.precision == "day"
    assert span.start.date().isoformat() == "2026-12-10"
    assert span.start.hour == 0
    assert span.end.hour == 23 and span.end.minute == 59
    assert span.end > span.start


def test_week_hint_is_week_precision():
    span = resolve_range("上周", NOW)
    assert span.precision == "week"
    assert span.start.weekday() == 0
    assert (span.end - span.start).days == 6


def test_season_inference_from_last_year():
    span = resolve_range("去年夏天", NOW)
    assert span.precision == "season"
    assert span.start.year == 2025 and span.start.month == 6
    assert span.end.year == 2025 and span.end.month == 8


def test_month_and_year_precision():
    assert resolve_range("3月", NOW).precision == "month"
    assert resolve_range("去年", NOW).precision == "year"
    assert resolve_range("现在", NOW).precision == "minute"


def test_unknown_hint_returns_none_bounds():
    span = resolve_range("很久很久以前某个说不清的日子", NOW)
    assert span.precision == "unknown"
    assert span.start is None and span.end is None


def test_save_drafts_writes_range(tmp_path):
    store = SQLiteEventStore(tmp_path / "events.db")
    saved = save_drafts(
        [EventDraft(title="去年夏天去海边", content="玩得很开心", when_hint="去年夏天")],
        store,
        now=NOW,
    )
    assert len(saved) == 1
    e = store.get(saved[0].id)
    assert e.occurred_precision == "season"
    # 库里按 UTC 存，按应用时区（默认北京）还原挂钟字段
    start = e.occurred_start.astimezone(app_tz())
    end = e.occurred_end.astimezone(app_tz())
    assert start.month == 6
    assert end.month == 8
    assert e.occurred_at == e.occurred_start  # 锚点 = 区间起点


def test_unknown_hint_anchors_to_now_without_fake_range(tmp_path):
    store = SQLiteEventStore(tmp_path / "events.db")
    saved = save_drafts(
        [EventDraft(title="记不清哪天的事", when_hint="说不上来什么时候")],
        store,
        now=NOW,
    )
    e = store.get(saved[0].id)
    assert e.occurred_precision == "unknown"
    assert e.occurred_start is None and e.occurred_end is None
    # 锚点退化为记录时刻（库里按 UTC 存，比对绝对时刻而非挂钟字段）
    assert e.occurred_at.astimezone().replace(tzinfo=None) == NOW


def test_old_rows_backfilled_and_preserved(tmp_path):
    """旧库表结构没有三个新列：升级后加列 + 回填，原行与 occurred_at 原封不动。"""
    import sqlite3

    db = tmp_path / "events.db"
    # 手动建一张"旧版" events 表并插入一行，模拟升级前的真实库
    conn = sqlite3.connect(str(db))
    conn.execute(
        """CREATE TABLE events (
            id TEXT PRIMARY KEY, occurred_at TEXT NOT NULL, recorded_at TEXT NOT NULL,
            source TEXT NOT NULL, type TEXT NOT NULL, title TEXT NOT NULL,
            content TEXT NOT NULL, tags TEXT NOT NULL, entities TEXT NOT NULL,
            mood TEXT, importance REAL NOT NULL, metric_refs TEXT NOT NULL,
            embedding_ref TEXT)"""
    )
    conn.execute(
        """INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        ("old-id-001", "2025-01-02T08:30:00+08:00", "2025-01-02T08:35:00+08:00",
         "dialogue", "experience", "升级前的旧记录", "不能丢", "[]", "[]",
         None, 0.5, "[]", None),
    )
    conn.commit()
    conn.close()

    # 用新代码打开：应自动加列并回填，不报错、不丢行
    store = SQLiteEventStore(db)
    got = store.get("old-id-001")
    assert got is not None
    assert got.title == "升级前的旧记录"
    assert got.content == "不能丢"
    assert got.occurred_at.date().isoformat() == "2025-01-02"
    assert got.occurred_start == got.occurred_at
    assert got.occurred_end == got.occurred_at
    assert got.occurred_precision == "minute"


# ---------- 时段词：只有"哪个半天"时收窄到小时级 ----------

def test_last_night_narrows_to_evening():
    span = resolve_range("昨晚", NOW)
    assert span.precision == "hour"
    assert span.start.date().isoformat() == "2026-12-10"
    assert (span.start.hour, span.end.hour) == (18, 23)
    assert span.end > span.start


def test_today_noon_and_period_only():
    span = resolve_range("今天中午", NOW)
    assert span.precision == "hour"
    assert span.start.date().isoformat() == "2026-12-11"
    assert (span.start.hour, span.end.hour) == (12, 13)

    # 只给时段、没给日期：下午已开始（15:34）→ 算今天
    assert resolve_range("下午", NOW).start.date().isoformat() == "2026-12-11"
    # 晚上还没到（18:00 > 15:34）→ 算昨天，避免记到未来
    assert resolve_range("晚上", NOW).start.date().isoformat() == "2026-12-10"


def test_month_day_not_swallowed_by_month():
    """'3月5日' 必须解析成那天，而不是整月（旧实现会走 X月 分支）。"""
    span = resolve_range("3月5日", NOW)
    assert span.precision == "day"
    assert span.start.date().isoformat() == "2026-03-05"


def test_extract_time_hint_from_text():
    assert extract_time_hint("昨晚打篮球") == "昨晚"
    assert extract_time_hint("今天中午吃了东北乡") == "今天中午"
    assert extract_time_hint("昨天下午去超市买东西") == "昨天下午"
    assert extract_time_hint("买了华为手机寄给妈妈") == ""


def test_day_window_uses_app_timezone():
    """库里 recorded_at 常是 UTC（服务器系统时区），日界必须按 Asia/Shanghai 算。"""
    from datetime import timedelta, timezone

    from assistant.recall import app_tz

    base = datetime(2026, 12, 10, 6, 45, tzinfo=timezone.utc).astimezone(app_tz())
    span = resolve_range("昨天", base)
    assert span.start.utcoffset() == timedelta(hours=8)
    # UTC 12-10 06:45 = 北京 12-10 14:45，"昨天"应是北京 12-09 整天
    assert span.start.date().isoformat() == "2026-12-09"
    assert span.start.hour == 0 and span.start.utcoffset().total_seconds() == 8 * 3600
