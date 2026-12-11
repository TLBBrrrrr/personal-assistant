#!/usr/bin/env python3
"""按记录时刻重算历史事件的发生时间区间（只动时间三字段，不动正文/标题/id）。

背景：新功能上线前的历史记录，occurred_start/end 是迁移时用记录时刻回填的占位值，
并没有真正解析正文里的「昨晚」「今天中午」。本脚本用 recorded_at 作基准，
从标题+正文里提取时间词重新解析，把发生区间修正回真实时段。

用法：
    python scripts/reanalyze_times.py                 # 只看差异（dry-run，默认）
    python scripts/reanalyze_times.py --apply          # 备份后写库
    python scripts/reanalyze_times.py --db /path/events.db
    python scripts/reanalyze_times.py --all            # 连没有时间词的也列出来

安全约定：
- 默认 dry-run，只打印不写。
- --apply 前自动把库备份成 events.db.bak_<时间戳>，备份失败就中止。
- 没有时间词的记录原样保留（记录那一刻即当时，不改成"时间不详"）。
- 只更新 occurred_at / occurred_start / occurred_end / occurred_precision。
"""
from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "events.db"
sys.path.insert(0, str(ROOT / "src"))

from assistant.recall import app_tz, extract_time_hint, resolve_range  # noqa: E402
from assistant.recall.sqlite_store import SQLiteEventStore  # noqa: E402


def _local(dt: datetime) -> datetime:
    """统一按应用时区显示，避免库里 UTC 时间和本地日期对不上。"""
    return dt.astimezone(app_tz())


def _fmt(dt: datetime | None) -> str:
    if dt is None:
        return "-"
    return _local(dt).strftime("%Y-%m-%d %H:%M")


def _show(e) -> str:
    if e.occurred_start is None:
        return "时间不详"
    return f"{_fmt(e.occurred_start)} ~ {_fmt(e.occurred_end)} ({e.occurred_precision})"


def main() -> int:
    parser = argparse.ArgumentParser(description="重算历史事件发生时间")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="事件库路径")
    parser.add_argument("--apply", action="store_true", help="写库（默认只预览）")
    parser.add_argument("--all", action="store_true", help="列出没有时间词、跳过的记录")
    args = parser.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"库不存在：{db_path}")
        return 1

    store = SQLiteEventStore(db_path)
    events = store.all_events()
    if not events:
        print(f"{db_path} 里没有事件。")
        return 0

    print(f"库：{db_path}  共 {len(events)} 条  模式：{'写库' if args.apply else '预览'}\n")

    changes: list[tuple[str, str, str, str, str]] = []
    skipped: list[tuple[str, str]] = []
    for e in events:
        hint = extract_time_hint(f"{e.title} {e.content}")
        if not hint:
            skipped.append((e.title, _local(e.recorded_at).strftime("%Y-%m-%d %H:%M")))
            continue
        # 基准必须是记录时刻，不是"现在"——否则"昨晚"会算到跑脚本的那天。
        # 再转成应用时区：库里可能是 UTC 存储，日界要按用户本地（默认 Asia/Shanghai）算。
        base = e.recorded_at.astimezone(app_tz())
        span = resolve_range(hint, base)
        if span.start is None:
            skipped.append((e.title, _local(e.recorded_at).strftime("%Y-%m-%d %H:%M")))
            continue
        new_at = span.start
        if (
            e.occurred_start == span.start
            and e.occurred_end == span.end
            and e.occurred_precision == span.precision
            and e.occurred_at == new_at
        ):
            continue
        changes.append((e.title, _local(e.recorded_at).strftime("%Y-%m-%d %H:%M"), hint, _show(e),
                        f"{_fmt(span.start)} ~ {_fmt(span.end)} ({span.precision})"))
        if args.apply:
            store.update(
                e.id,
                {
                    "occurred_at": new_at,
                    "occurred_start": span.start,
                    "occurred_end": span.end,
                    "occurred_precision": span.precision,
                },
            )

    for title, rec, hint, old, new in changes:
        print(f"● {title}   记录于 {rec}   识别词「{hint}」")
        print(f"    旧：{old}")
        print(f"    新：{new}")

    if args.all and skipped:
        print("\n以下记录正文没有时间词（保持原样）：")
        for title, rec in skipped:
            print(f"  - {title}（记录于 {rec}）")

    print(f"\n需要修正 {len(changes)} 条，跳过 {len(skipped)} 条。")
    if not args.apply:
        if changes:
            print("这是预览。确认无误后加 --apply 写库（会自动先备份）。")
    else:
        print("已写库。")
    return 0


def _backup(db_path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = db_path.with_name(f"{db_path.name}.bak_{stamp}")
    shutil.copy2(db_path, target)
    return target


if __name__ == "__main__":
    # --apply 必须先备份：备份失败直接退出，不冒险写库
    if "--apply" in sys.argv:
        db = DEFAULT_DB
        if "--db" in sys.argv:
            idx = sys.argv.index("--db")
            if idx + 1 < len(sys.argv):
                db = Path(sys.argv[idx + 1])
        if db.exists():
            print(f"已备份：{_backup(db)}")
    sys.exit(main())
