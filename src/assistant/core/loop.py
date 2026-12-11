"""对话循环：管理多轮消息历史，并在每轮结束后触发 post-turn hook。

事件记录链路：
- 一次模型调用产出 reply + events。
- 落库前用相似度比对全库：若像在补充既有事件，则不新建，改为追问用户确认。
- 下一轮若用户确认（规则判定，不再调模型），把细节追加进原事件；否则按新事件落库。
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from assistant.models import EventDraft

if TYPE_CHECKING:
    from pydantic_ai import Agent
    from assistant.recall import SQLiteEventStore


@dataclass
class TurnResult:
    """一轮对话的结果。"""

    user_input: str
    output: str
    hook_notes: list[str] = field(default_factory=list)


# post-turn hook 签名：(user_input, assistant_output, message_history) -> 备注字符串或 None
PostTurnHook = Callable[[str, str, list[Any]], str | None]


@dataclass
class _PendingMerge:
    """等待用户确认的合并：草稿 + 命中的原事件。"""

    draft: EventDraft
    event_id: str
    event_title: str
    created_at: float = field(default_factory=time.time)


@dataclass
class Conversation:
    """一次会话，持有跨轮消息历史、hook 列表与待确认的合并请求。

    event_store + auto_record 同时提供时才落库，便于测试与 CLI/API 分别控制。
    merge_enabled 打开时，落库前会先比对相似度；命中则追问而不是直接新建。
    """

    agent: "Agent"
    history_limit: int = 0
    hooks: list[PostTurnHook] = field(default_factory=list)
    event_store: "SQLiteEventStore | None" = None
    auto_record: bool = False
    dedup_hours: int = 24
    merge_enabled: bool = True
    _messages: list[Any] = field(default_factory=list)
    _pending_merges: list[_PendingMerge] = field(default_factory=list)

    def add_hook(self, hook: PostTurnHook) -> None:
        self.hooks.append(hook)

    def _trim(self, messages: list[Any]) -> list[Any]:
        """按配置截断历史（0 表示不截断）。"""
        if self.history_limit <= 0:
            return messages
        return messages[-self.history_limit :]

    def _append_synthetic(self, user_text: str, assistant_text: str) -> None:
        """把规则处理的这一轮补进历史，保持多轮上下文连续。"""
        from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, UserPromptPart

        self._messages = self._trim(
            [
                *self._messages,
                ModelRequest(parts=[UserPromptPart(content=user_text)]),
                ModelResponse(parts=[TextPart(content=assistant_text)]),
            ]
        )

    @staticmethod
    def _ask_text(pending: _PendingMerge, index: int, total: int) -> str:
        """生成一条追问；total>1 时说明进度，便于用户逐条答复。"""
        hint = f"（第 {index}/{total} 条）" if total > 1 else ""
        return (
            f"这件事和你之前记的《{pending.event_title}》很像{hint}，"
            f"是想补充到那条记录里吗？回复「是」追加，回复「不用」另记一条。"
        )

    def _resolve_pending(self, user_input: str, notes: list[str]) -> str | None:
        """逐条处理队首待确认项：规则判定答复 → 追加或新建 → 追问下一条。"""
        if not self._pending_merges:
            return None

        from assistant.recall.merge import parse_confirmation
        from assistant.recall import save_drafts

        pending = self._pending_merges.pop(0)  # 消费队首
        verdict = parse_confirmation(user_input)

        if verdict is True:
            updated = self.event_store.append_detail(
                pending.event_id,
                content=pending.draft.content or pending.draft.title,
                tags=pending.draft.tags,
                entities=pending.draft.entities,
            )
            if updated is not None:
                notes.append(f"[已补充到《{pending.event_title}》]")
                reply = f"已把细节补充到《{pending.event_title}》那条记录。"
            else:
                notes.append("[补充失败：原记录不存在，已按新事件记录]")
                save_drafts([pending.draft], self.event_store, dedup_hours=self.dedup_hours)
                reply = "原记录已不存在，我按新事件记下了。"
        elif verdict is False:
            save_drafts([pending.draft], self.event_store, dedup_hours=self.dedup_hours)
            notes.append("[按新事件记录]")
            reply = "好，另记一条新的。"
        else:
            # 含糊答复：当作否定处理，避免悬空状态，同时不丢草稿
            save_drafts([pending.draft], self.event_store, dedup_hours=self.dedup_hours)
            notes.append("[未明确确认，按新事件记录]")
            reply = "没听清是否补充，我先按新事件记下了。"

        # 还有未确认项：把下一条追问接在结果后面，继续逐条处理
        if self._pending_merges:
            nxt = self._pending_merges[0]
            reply = f"{reply}\n\n{self._ask_text(nxt, 1, len(self._pending_merges))}"
            notes.append(f"[还有 {len(self._pending_merges)} 条待确认]")

        self._append_synthetic(user_input, reply)
        return reply

    def run_turn(self, user_input: str) -> TurnResult:
        """执行一轮对话：处理待确认 → 模型调用 → 相似度比对 → 落库或追问。"""
        notes: list[str] = []

        # 待确认合并优先：纯规则处理，不再调用模型
        if self._pending_merges:
            handled = self._resolve_pending(user_input, notes)
            if handled is not None:
                for hook in self.hooks:
                    try:
                        note = hook(user_input, handled, self._messages)
                        if note:
                            notes.append(note)
                    except Exception as exc:
                        notes.append(f"[hook 失败: {type(exc).__name__}: {exc}]")
                return TurnResult(user_input=user_input, output=handled, hook_notes=notes)

        # 正常对话：一次模型调用产出 reply+events
        kwargs: dict[str, Any] = {}
        if self._messages:
            kwargs["message_history"] = self._messages

        result = self.agent.run_sync(user_input, **kwargs)
        self._messages = self._trim(result.all_messages())

        output = result.output
        reply = output.reply if hasattr(output, "reply") else str(output)
        drafts = getattr(output, "events", []) or []

        if self.auto_record and self.event_store is not None and drafts:
            try:
                from assistant.recall import save_drafts
                from assistant.recall.merge import find_similar

                to_save: list[EventDraft] = []
                for draft in drafts:
                    if not draft.title or not draft.title.strip():
                        continue
                    match = (
                        find_similar(draft, self.event_store)
                        if self.merge_enabled
                        else None
                    )
                    if match is not None:
                        self._pending_merges.append(
                            _PendingMerge(
                                draft=draft,
                                event_id=match.event.id,
                                event_title=match.event.title,
                            )
                        )
                        notes.append(
                            f"[疑似补充《{match.event.title}》（相似度 {match.score:.2f}），等待确认]"
                        )
                    else:
                        to_save.append(draft)

                # 有多少条命中就追问多少条：先问队首，逐条确认
                if self._pending_merges:
                    reply = self._ask_text(
                        self._pending_merges[0], 1, len(self._pending_merges)
                    )

                if to_save:
                    saved = save_drafts(
                        to_save, self.event_store, dedup_hours=self.dedup_hours
                    )
                    if saved:
                        titles = "、".join(e.title for e in saved[:3])
                        more = " 等" if len(saved) > 3 else ""
                        notes.append(f"[已记录 {len(saved)} 条事件：{titles}{more}]")
            except Exception as exc:  # 落库失败不影响主对话
                notes.append(f"[记录失败: {type(exc).__name__}]")

        for hook in self.hooks:
            try:
                note = hook(user_input, reply, self._messages)
                if note:
                    notes.append(note)
            except Exception as exc:
                notes.append(f"[hook 失败: {type(exc).__name__}: {exc}]")

        return TurnResult(
            user_input=user_input,
            output=reply,
            hook_notes=notes,
        )

    @property
    def turn_count(self) -> int:
        """已进行的轮数（按 user 消息数估算）。"""
        return sum(
            1
            for m in self._messages
            if getattr(m, "parts", None)
            and any(type(p).__name__ == "UserPromptPart" for p in m.parts)
        )


def run_turn(agent: "Agent", user_input: str, conversation: list[Any] | None = None) -> TurnResult:
    """便捷函数：无状态地跑一轮（用于测试）。"""
    conv = Conversation(agent=agent)
    if conversation:
        conv._messages = conversation
    return conv.run_turn(user_input)
