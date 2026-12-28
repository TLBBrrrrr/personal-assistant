"""佳明数据后台同步调度器（随服务进程运行，前台不参与定时）。

设计要点：
- 单一后台 daemon 线程，每天北京时间 03:00 触发一次同步；用 Event.wait 可中断等待，
  不占 CPU、不阻塞服务退出。
- 采用「覆盖最近 3 天 + upsert 幂等」而非游标增量：凌晨 3 点时当天数据尚未产生，
  若用游标会把游标提前推到当天末尾导致当天后续数据漏同步；覆盖式天然免疫此问题，
  也能容忍佳明数据延迟 1~2 天上传。
- 手动按钮与定时任务共用同一执行入口 run_sync()，带运行锁防并发、记录最近状态供查询。
- 凭据仍只从 .env_garmin 读入内存，不打印、不入日志。
"""

from __future__ import annotations

import logging
import threading
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

from assistant.config import Settings
from assistant.metrics.sqlite_store import SQLiteMetricStore
from assistant.sport.client import PersonalAPIClient
from assistant.sport.sync import SyncReport, sync

log = logging.getLogger(__name__)

# 北京时间固定 UTC+8，不依赖服务器系统时区（服务器通常是 UTC）
BEIJING_TZ = timezone(timedelta(hours=8))
DAILY_HOUR = 3       # 每天北京时间 03:00
DAILY_MINUTE = 0
COVER_DAYS = 3       # 每次覆盖最近 3 天（含当天），upsert 幂等


@dataclass
class SyncStatus:
    running: bool = False
    last_run_at: str | None = None
    last_summary: str = ""
    last_error: str | None = None
    run_count: int = 0


_status = SyncStatus()
_status_lock = threading.Lock()
_run_lock = threading.Lock()


def beijing_today() -> str:
    """北京时间当天 YYYY-MM-DD。"""
    return datetime.now(BEIJING_TZ).date().isoformat()


def _seconds_until_next_run(now: datetime | None = None) -> float:
    """距下一个北京时间 03:00 的秒数（恒为正）。"""
    now = now or datetime.now(BEIJING_TZ)
    target = now.replace(hour=DAILY_HOUR, minute=DAILY_MINUTE, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return max(1.0, (target - now).total_seconds())


def get_status() -> dict[str, Any]:
    """返回同步状态快照（供前端轮询与运维查看）。"""
    with _status_lock:
        return asdict(_status)


def run_sync(settings: Settings, *, days: int = COVER_DAYS) -> SyncReport | None:
    """执行一次同步。若已有同步在跑，直接返回 None（不排队、不并发）。"""
    if not _run_lock.acquire(blocking=False):
        log.info("佳明同步已在运行，跳过本次触发")
        return None
    with _status_lock:
        _status.running = True
    try:
        store = SQLiteMetricStore(settings.data_dir / settings.metrics_db)
        with PersonalAPIClient.from_file(settings.garmin_api_key_file) as client:
            report = sync(client, store, end_date=beijing_today(), days=days)
        with _status_lock:
            _status.last_run_at = datetime.now(BEIJING_TZ).isoformat()
            _status.last_summary = report.summary()
            _status.last_error = "；".join(report.errors[:5]) if report.errors else None
            _status.run_count += 1
        log.info("佳明同步完成：%s", report.summary())
        return report
    except Exception as exc:  # noqa: BLE001 - 同步边界：记录错误并向调用方抛
        msg = f"{type(exc).__name__}: {str(exc).splitlines()[0][:200]}"
        with _status_lock:
            _status.last_run_at = datetime.now(BEIJING_TZ).isoformat()
            _status.last_error = msg
            _status.last_summary = "同步失败"
            _status.run_count += 1
        log.warning("佳明同步失败：%s", msg)
        raise
    finally:
        with _status_lock:
            _status.running = False
        _run_lock.release()


def trigger_sync(settings: Settings) -> dict[str, Any]:
    """供手动按钮调用：后台线程启动一次同步，立即返回当前状态。"""
    if _run_lock.locked():
        return {"started": False, "running": True}
    t = threading.Thread(
        target=lambda: _safe_run(settings),
        daemon=True,
        name="garmin-sync-manual",
    )
    t.start()
    return {"started": True, "running": True}


def _safe_run(settings: Settings) -> None:
    try:
        run_sync(settings)
    except Exception:  # noqa: BLE001 - 后台线程内吞掉异常，状态已记录
        pass


def start_scheduler(settings: Settings) -> threading.Event:
    """启动每日后台定时线程，返回 stop_event 便于优雅停止。"""
    stop = threading.Event()

    def _loop() -> None:
        while not stop.wait(_seconds_until_next_run()):
            try:
                run_sync(settings)
            except Exception:  # noqa: BLE001 - 定时边界：失败已记入状态，线程继续存活
                pass

    t = threading.Thread(target=_loop, daemon=True, name="garmin-sync-daily")
    t.start()
    log.info("佳明每日定时同步已启动（每天北京时间 %02d:%02d，覆盖最近 %d 天）",
             DAILY_HOUR, DAILY_MINUTE, COVER_DAYS)
    return stop
