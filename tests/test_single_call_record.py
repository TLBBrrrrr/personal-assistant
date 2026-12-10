"""单次模型调用完成对话+事件记录的链路测试（离线，用 TestModel）。

验证：结构化输出 TurnOutput 的 reply 正确返回、events 自动落库、
auto_record 开关生效、去重生效、模型感知一致（reply 由模型自己产出）。
"""

from __future__ import annotations

from datetime import datetime

from pydantic_ai import Agent
from pydantic_ai.models.test import TestModel

from assistant.config import Settings
from assistant.core import Conversation, build_agent
from assistant.models import EventDraft, TurnOutput
from assistant.providers import build_provider
from assistant.recall import SQLiteEventStore, save_drafts
from assistant.tools import build_default_registry


def make_agent_with_output(reply: str, drafts: list[EventDraft]) -> Agent:
    """构造一个输出可控的 Agent，模拟模型一次产出 reply+events。"""
    model = TestModel(
        call_tools=[],
        custom_output_args={"reply": reply, "events": [d.model_dump() for d in drafts]},
    )
    return Agent(model, instructions="test", output_type=TurnOutput)


def draft(title: str, **kw) -> EventDraft:
    defaults = dict(title=title, content=title, type="experience", when_hint="")
    defaults.update(kw)
    return EventDraft(**defaults)


def test_save_drafts_lands_events(tmp_path):
    store = SQLiteEventStore(tmp_path / "events.db")
    saved = save_drafts([draft("明天和小明开会")], store)
    assert len(saved) == 1
    assert store.count() == 1
    assert store.find("小明")


def test_save_drafts_dedups(tmp_path):
    store = SQLiteEventStore(tmp_path / "events.db")
    save_drafts([draft("重复标题")], store)
    save_drafts([draft("重复标题")], store)
    assert store.count() == 1  # 24h 内同标题不重复记


def test_save_drafts_skips_empty_title(tmp_path):
    store = SQLiteEventStore(tmp_path / "events.db")
    saved = save_drafts([draft(""), draft("有效事件")], store)
    assert len(saved) == 1
    assert saved[0].title == "有效事件"


def test_conversation_single_call_records_events(tmp_path):
    """核心：一次 run_turn 同时拿到 reply 并把 events 落库。"""
    store = SQLiteEventStore(tmp_path / "events.db")
    agent = make_agent_with_output(
        "好的，我记下了明天三点和小明开会", [draft("明天和小明开会", when_hint="明天")]
    )
    conv = Conversation(agent=agent, event_store=store, auto_record=True)

    result = conv.run_turn("帮我记一件事：明天三点和小明开会")

    assert result.output == "好的，我记下了明天三点和小明开会"
    assert store.count() == 1
    assert any("已记录" in n for n in result.hook_notes)


def test_conversation_auto_record_off_skips_store(tmp_path):
    """关闭自动记录时，即使模型产出 events 也不落库。"""
    store = SQLiteEventStore(tmp_path / "events.db")
    agent = make_agent_with_output("回复", [draft("不该被记录")])
    conv = Conversation(agent=agent, event_store=store, auto_record=False)

    result = conv.run_turn("你好")
    assert result.output == "回复"
    assert store.count() == 0


def test_conversation_no_events_no_record(tmp_path):
    """寒暄：模型产出空 events，不落库。"""
    store = SQLiteEventStore(tmp_path / "events.db")
    agent = make_agent_with_output("你好，有什么可以帮你？", [])
    conv = Conversation(agent=agent, event_store=store, auto_record=True)

    result = conv.run_turn("你好")
    assert store.count() == 0
    assert not any("已记录" in n for n in result.hook_notes)


def test_build_agent_uses_turn_output():
    """主 Agent 必须配置结构化输出，否则单次调用方案不成立。"""
    settings = Settings(provider="test")
    provider = build_provider(settings)
    agent = build_agent(settings, build_default_registry(), provider)
    result = agent.run_sync("你好")
    assert isinstance(result.output, TurnOutput)
    assert isinstance(result.output.reply, str)
