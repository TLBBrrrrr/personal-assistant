"""事件补充合并测试：相似度判定、确认状态机、正文追加。

全程离线，临时库（tmp_path），不碰正式 data/。
"""

from __future__ import annotations

from datetime import datetime

from pydantic_ai import Agent
from pydantic_ai.models.test import TestModel

from assistant.core import Conversation
from assistant.models import EventDraft, TurnOutput
from assistant.recall import SQLiteEventStore, save_drafts
from assistant.recall.merge import find_similar, parse_confirmation, text_similarity, time_factor
from assistant.recall.sqlite_store import SQLiteEventStore as Store

NOW = datetime(2026, 12, 11, 15, 34)


def draft(title: str, content: str = "", tags: list[str] | None = None, when: str = "") -> EventDraft:
    return EventDraft(
        title=title,
        content=content or title,
        tags=tags or [],
        when_hint=when,
    )


# ---------- 相似度 ----------
def test_text_similarity_same_thing():
    a = draft("昨晚打篮球三小时", "昨晚和同事打篮球，打了三个小时，很累", ["运动"])
    from assistant.models import Event

    e = Event(
        id="x", occurred_at=NOW, recorded_at=NOW,
        title="昨晚打篮球", content="昨晚打篮球打得很爽，浑身酸疼", tags=["运动", "篮球"],
    )
    assert text_similarity(a, e) > 0.25


def test_text_similarity_unrelated():
    a = draft("买机票去三亚", "下周去三亚的机票买好了", ["旅行"])
    from assistant.models import Event

    e = Event(
        id="y", occurred_at=NOW, recorded_at=NOW,
        title="团队周会纪要", content="下午开了两小时项目进度会", tags=["工作"],
    )
    assert text_similarity(a, e) < 0.15


def test_time_factor_near_vs_far():
    near = time_factor(NOW, NOW)
    far = time_factor(NOW, datetime(2020, 1, 1))
    assert near > far


def test_find_similar_picks_top(tmp_path):
    store = Store(tmp_path / "events.db")
    save_drafts(
        [
            draft("打篮球很累", "昨晚打篮球三小时，今天浑身酸疼", ["运动"], "昨天"),
            draft("吃牛肉汤", "昨晚吃了一碗牛肉汤", ["美食"], "昨天"),
        ],
        store,
        now=NOW,
    )
    match = find_similar(draft("昨晚又打篮球", "昨晚打篮球打了很久，腿很酸", ["运动"], "昨天"), store, now=NOW)
    assert match is not None
    assert "篮球" in match.event.title


def test_find_similar_none_for_unrelated(tmp_path):
    store = Store(tmp_path / "events.db")
    save_drafts([draft("周会纪要", "下午开了项目进度会", ["工作"], "昨天")], store, now=NOW)
    assert find_similar(draft("买新车", "刚提了辆新车，很开心", ["购物"], "昨天"), store, now=NOW) is None


# ---------- 确认词 ----------
def test_parse_confirmation():
    assert parse_confirmation("是") is True
    assert parse_confirmation("对的") is True
    assert parse_confirmation("确认") is True
    assert parse_confirmation("不是") is False
    assert parse_confirmation("不用") is False
    assert parse_confirmation("另记一条") is False
    assert parse_confirmation("今天天气不错") is None


# ---------- 正文追加 ----------
def test_append_detail_merges_content_and_tags(tmp_path):
    store = Store(tmp_path / "events.db")
    saved = save_drafts([draft("打篮球", "昨晚打篮球很爽", ["运动"], "昨天")], store, now=NOW)
    eid = saved[0].id

    updated = store.append_detail(eid, "今天发现膝盖有点酸", ["篮球", "健康"], recorded_at=NOW)
    assert updated is not None
    assert "昨晚打篮球很爽" in updated.content
    assert "膝盖有点酸" in updated.content
    assert set(updated.tags) == {"运动", "篮球", "健康"}
    assert store.count() == 1  # 没有新增行


# ---------- 状态机：追问 → 确认 / 否认 ----------
def make_agent(reply: str, drafts: list[EventDraft]) -> Agent:
    model = TestModel(
        call_tools=[],
        custom_output_args={"reply": reply, "events": [d.model_dump() for d in drafts]},
    )
    return Agent(model, instructions="test", output_type=TurnOutput)


def test_confirm_appends_instead_of_new(tmp_path):
    store = Store(tmp_path / "events.db")
    save_drafts([draft("打篮球很爽", "昨晚和同事打篮球三小时", ["运动"], "昨天")], store, now=NOW)

    agent = make_agent("已记下打篮球", [draft("昨晚又打篮球", "昨晚打篮球三小时，今天腿酸", ["运动"], "昨天")])
    conv = Conversation(agent=agent, event_store=store, auto_record=True)

    r1 = conv.run_turn("昨晚又去打篮球了，打了三小时")
    assert store.count() == 1  # 没新建
    assert "很像" in r1.output and "补充" in r1.output

    r2_agent = make_agent("确认了", [])
    conv.agent = r2_agent
    r2 = conv.run_turn("是")
    assert store.count() == 1
    assert "补充" in r2.output
    assert "腿酸" in store.all_events()[0].content


def test_deny_creates_new_event(tmp_path):
    store = Store(tmp_path / "events.db")
    save_drafts([draft("打篮球很爽", "昨晚打篮球三小时", ["运动"], "昨天")], store, now=NOW)

    agent = make_agent("已记下", [draft("打篮球新的一次", "又一次打篮球", ["运动"], "昨天")])
    conv = Conversation(agent=agent, event_store=store, auto_record=True)
    conv.run_turn("又打篮球了")

    conv.agent = make_agent("好的", [])
    r = conv.run_turn("不用，另记一条")
    assert store.count() == 2
    assert "新的" in r.output


def test_multiple_matches_asked_one_by_one(tmp_path):
    """一轮抽出多条、各自命中相似档案时，逐条追问、逐条确认。"""
    store = Store(tmp_path / "events.db")
    save_drafts(
        [
            draft("打篮球很爽", "昨晚打篮球三小时", ["运动"], "昨天"),
            draft("吃牛肉汤", "昨晚吃了一碗牛肉汤", ["美食"], "昨天"),
        ],
        store,
        now=NOW,
    )

    agent = make_agent(
        "已记下",
        [
            draft("又打篮球", "昨晚打篮球很久，腿酸", ["运动"], "昨天"),
            draft("又吃牛肉汤", "昨晚吃了牛肉汤，很暖", ["美食"], "昨天"),
        ],
    )
    conv = Conversation(agent=agent, event_store=store, auto_record=True)

    r1 = conv.run_turn("昨晚打篮球了，还吃了牛肉汤")
    assert store.count() == 2  # 都未新建
    assert "1/2" in r1.output and "篮球" in r1.output  # 先问第一条
    assert len(conv._pending_merges) == 2

    # 第一条确认 → 追加，并自动追问第二条
    conv.agent = make_agent("ok", [])
    r2 = conv.run_turn("是")
    assert "牛肉汤" in r2.output  # 追问第二条
    assert "篮球" in store.all_events()[0].content or any(
        "腿酸" in e.content for e in store.all_events()
    )
    assert len(conv._pending_merges) == 1

    # 第二条否认 → 按新事件落库，队列清空
    conv.agent = make_agent("ok", [])
    r3 = conv.run_turn("不用")
    assert store.count() == 3
    assert not conv._pending_merges
    assert "待确认" not in r3.output


def test_no_question_when_unrelated(tmp_path):
    """不相关的新事直接落库，不追问。"""
    store = Store(tmp_path / "events.db")
    save_drafts([draft("打篮球", "昨晚打篮球", ["运动"], "昨天")], store, now=NOW)

    agent = make_agent("已记下买车", [draft("买了辆新车", "今天提了辆红色小车", ["购物"], "今天")])
    conv = Conversation(agent=agent, event_store=store, auto_record=True)
    r = conv.run_turn("今天提车了")
    assert store.count() == 2
    assert "补充" not in r.output
    assert "已记录" in " ".join(r.hook_notes)
