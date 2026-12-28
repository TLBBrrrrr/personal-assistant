"""佳明后台调度器测试：只测纯逻辑，不连 Garmin、不碰正式库。"""

from __future__ import annotations

from datetime import datetime, timedelta

from assistant.sport.scheduler import (
    BEIJING_TZ,
    COVER_DAYS,
    DAILY_HOUR,
    DAILY_MINUTE,
    _seconds_until_next_run,
    beijing_today,
    get_status,
)


def test_seconds_until_next_run_before_3am():
    """北京时间 02:30 时，距 03:00 为 30 分钟。"""
    now = datetime(2026, 12, 28, 2, 30, tzinfo=BEIJING_TZ)
    assert abs(_seconds_until_next_run(now) - 1800) < 1


def test_seconds_until_next_run_after_3am():
    """北京时间 03:00 整点刚过，等到次日 03:00（24 小时）。"""
    now = datetime(2026, 12, 28, 3, 0, 1, tzinfo=BEIJING_TZ)
    assert abs(_seconds_until_next_run(now) - 86400) < 2


def test_seconds_until_next_run_afternoon():
    """北京时间 15:00 时，距次日 03:00 为 12 小时。"""
    now = datetime(2026, 12, 28, 15, 0, tzinfo=BEIJING_TZ)
    assert abs(_seconds_until_next_run(now) - 43200) < 1


def test_daily_config():
    assert DAILY_HOUR == 3
    assert DAILY_MINUTE == 0
    assert COVER_DAYS >= 1


def test_beijing_today_is_8h_ahead_of_utc_at_evening():
    """UTC 12-28 19:00 对应北京时间 12-29 03:00。"""
    from datetime import timezone
    utc = datetime(2026, 12, 28, 19, 0, tzinfo=timezone.utc)
    beijing = utc.astimezone(BEIJING_TZ)
    assert beijing.date().isoformat() == "2026-12-29"
    assert beijing.hour == 3


def test_get_status_shape():
    s = get_status()
    assert isinstance(s["running"], bool)
    assert isinstance(s["run_count"], int)
    assert "last_summary" in s
    assert "last_error" in s
