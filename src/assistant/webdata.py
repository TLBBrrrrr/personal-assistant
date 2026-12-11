"""首页引导数据组装：事件档案 + 指标概览 + 个性推荐（规则生成）。

设计要点：
- 推荐走规则而非模型调用：首屏同步加载，必须快且稳定；数据来自事件库 + 指标库。
- 主观/客观分库不变：这里只做读取聚合，不写库、不混存。
- 指标 payload 是 Garmin 原始 JSON，取值容错（缺字段时跳过，不抛异常）。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from assistant.metrics.sqlite_store import SQLiteMetricStore
from assistant.recall.sqlite_store import SQLiteEventStore


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt.isoformat()


def _payload(metric) -> dict[str, Any]:
    return metric.payload if isinstance(metric.payload, dict) else {}


def events_payload(store: SQLiteEventStore, limit: int = 50) -> list[dict[str, Any]]:
    """最近事件档案，按发生时间倒序。"""
    return [
        {
            "id": e.id,
            "title": e.title,
            "content": e.content,
            "type": e.type,
            "tags": list(e.tags),
            "mood": e.mood,
            "importance": e.importance,
            "occurred_at": _iso(e.occurred_at),
            "occurred_start": _iso(e.occurred_start) if e.occurred_start else None,
            "occurred_end": _iso(e.occurred_end) if e.occurred_end else None,
            "occurred_precision": e.occurred_precision,
        }
        for e in store.find(limit=limit)
    ]


def _metric_value(kind: str, payload: dict[str, Any]) -> tuple[str, str]:
    """把各 kind 的原始 payload 提取成 (展示值, 日期)。"""
    date = str(payload.get("calendarDate") or payload.get("date") or "")
    if kind == "sleep":
        secs = payload.get("sleepTimeSeconds")
        value = f"{secs / 3600:.1f}" if isinstance(secs, (int, float)) else "—"
    elif kind == "steps":
        value = str(payload.get("totalSteps", "—"))
    elif kind == "rhr":
        value = str(payload.get("restingHeartRate", "—"))
    elif kind == "hrv":
        value = str(payload.get("weeklyAvg", "—"))
    elif kind == "stress":
        v = payload.get("values") or payload.get("_avg_stress") or {}
        value = str(v.get("overallStressLevel", "—"))
    elif kind == "body_battery":
        value = str(payload.get("charged", "—"))
    else:
        value = "—"
    return value, date


def metrics_payload(store: SQLiteMetricStore) -> list[dict[str, Any]]:
    """今日指标概览：每种 kind 取最新一条。"""
    labels = {
        "sleep": ("睡眠", "小时"),
        "steps": ("步数", "步"),
        "rhr": ("静息心率", "bpm"),
        "hrv": ("HRV", "ms"),
        "stress": ("压力", ""),
        "body_battery": ("身体电量", ""),
    }
    out: list[dict[str, Any]] = []
    for kind, (label, unit) in labels.items():
        metric = store.latest(kind)
        if not metric:
            continue
        value, date = _metric_value(kind, _payload(metric))
        out.append(
            {
                "kind": kind,
                "label": label,
                "value": value,
                "unit": unit,
                "date": date or "最近",
            }
        )
    return out


def recommendations_payload(
    events: list[dict[str, Any]],
    metric_store: SQLiteMetricStore,
) -> list[dict[str, Any]]:
    """结合事件与指标生成推荐卡片（规则驱动，无模型延迟）。"""
    recs: list[dict[str, Any]] = []

    # 1) 睡眠
    sleep = metric_store.latest("sleep")
    if sleep:
        p = _payload(sleep)
        secs = p.get("sleepTimeSeconds")
        if isinstance(secs, (int, float)):
            hours = secs / 3600
            if hours < 7:
                recs.append(
                    _rec("r-sleep", "moon", "purple", "昨晚睡眠偏少",
                         f"睡了 {hours:.1f} 小时，低于 7 小时。今天适合安排轻度活动，早点休息。", "睡眠数据")
                )
            else:
                recs.append(
                    _rec("r-sleep", "moon", "purple", "睡眠状态不错",
                         f"昨晚睡了 {hours:.1f} 小时，恢复充分，适合推进需要专注的事。", "睡眠数据")
                )

    # 2) HRV
    hrv = metric_store.latest("hrv")
    if hrv:
        p = _payload(hrv)
        status = p.get("status", "")
        avg = p.get("weeklyAvg")
        if status == "UNBALANCED":
            detail = f"周均 {avg} ms，" if avg is not None else ""
            recs.append(
                _rec("r-hrv", "heart", "pink", "HRV 略低于基线",
                     f"{detail}身体可能还在恢复，今天避免高强度训练。", "HRV 数据")
            )
        elif status == "BALANCED":
            recs.append(
                _rec("r-hrv", "heart", "pink", "HRV 处于平衡区间",
                     f"周均 {avg} ms，恢复状态良好，可以安排正常强度的运动。", "HRV 数据")
            )

    # 3) 步数
    steps = metric_store.latest("steps")
    if steps:
        p = _payload(steps)
        total, goal = p.get("totalSteps"), p.get("stepGoal")
        if isinstance(total, (int, float)) and isinstance(goal, (int, float)) and goal:
            pct = total / goal
            if pct < 0.5:
                recs.append(
                    _rec("r-steps", "activity", "orange", "今天动一动",
                         f"目前 {total} 步，离目标 {goal} 步还有距离，饭后散个步吧。", "步数数据")
                )
            elif pct >= 1:
                recs.append(
                    _rec("r-steps", "activity", "green", "步数已达标",
                         f"今天 {total} 步，超过了 {goal} 步的目标，继续保持。", "步数数据")
                )

    # 4) 事件档案结合：最近工作类事件
    work = [e for e in events if e.get("type") == "工作"]
    if work:
        recs.append(
            _rec("r-event", "sparkles", "blue", f"回顾：{work[0]['title']}",
                 "这件事还记在档案里。需要的话可以直接问我细节，或帮你梳理后续待办。", "事件档案")
        )
    elif events:
        recs.append(
            _rec("r-event", "sparkles", "blue", "最近记录了不少小事",
                 f"档案里已有 {len(events)} 条记录，随时可以让我帮你回顾总结。", "事件档案")
        )

    # 兜底
    if not recs:
        recs.append(
            _rec("r-empty", "sparkles", "blue", "开始记录吧",
                 "随口说一件事，我会帮你记下来，以后随时能找回来。", "个人助理")
        )
    return recs[:4]


def _rec(id: str, icon: str, tone: str, title: str, text: str, source: str) -> dict[str, Any]:
    return {"id": id, "icon": icon, "tone": tone, "title": title, "text": text, "source": source}


def build_bootstrap(
    event_store: SQLiteEventStore,
    metric_store: SQLiteMetricStore,
    *,
    event_limit: int = 50,
) -> dict[str, Any]:
    events = events_payload(event_store, limit=event_limit)
    return {
        "events": events,
        "recommendations": recommendations_payload(events, metric_store),
        "metrics": metrics_payload(metric_store),
        "stats": {
            "event_count": event_store.count(),
            "metric_count": metric_store.count(),
        },
    }
