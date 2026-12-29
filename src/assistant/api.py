"""HTTP API：把对话能力暴露成 REST 服务，供网页/App 多终端访问。

设计要点：
- 每个 session_id 对应一个独立 Conversation，多终端互不串会话。
- X-API-Key 请求头鉴权；/health 免鉴权，便于探活与负载均衡。
- 复用 cli.py 的同一套初始化：Provider + Agent + 6 个工具 + post-turn hooks。
- 同步的 run_turn 放在线程池执行（FastAPI 的 def 路由天然如此），不阻塞事件循环。
- 每个会话一把锁，避免同一 session 并发请求导致消息历史竞争。

启动：
    PYTHONPATH=src uvicorn assistant.api:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import os
import secrets
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from assistant.config import Settings
from assistant.core import Conversation, build_agent, log_turn_hook
from assistant.metrics.sqlite_store import SQLiteMetricStore
from assistant.poetry import PoetryService, PoetryStore
from assistant.providers import ModelProvider, build_provider
from assistant.recall import SQLiteEventStore
from assistant.recall.tools import register_recall_tools
from assistant.sport import get_status as garmin_sync_status
from assistant.sport import start_scheduler as start_garmin_scheduler
from assistant.sport import trigger_sync as trigger_garmin_sync
from assistant.tools import ToolRegistry, build_default_registry
from assistant.users import COOKIE_NAME, User, UserError, UserStore
from assistant.webdata import build_bootstrap


# ---------- 请求/响应模型 ----------
class ChatRequest(BaseModel):
    message: str = Field(min_length=1, description="用户输入")
    session_id: str = Field(default="default", description="会话标识，多终端用不同值隔离")
    reset: bool = Field(default=False, description="为 true 时清空该会话的历史")


class ChatResponse(BaseModel):
    reply: str
    session_id: str
    turn_count: int
    hook_notes: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    provider: str
    sessions: int


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, description="账号")
    password: str = Field(min_length=1, description="密码")


class OkResponse(BaseModel):
    ok: bool


class LoginResponse(BaseModel):
    ok: bool
    token: str | None = None


class SessionResponse(BaseModel):
    authenticated: bool
    username: str | None = None
    is_owner: bool = False


class EventPatchRequest(BaseModel):
    """编辑事件档案：只接受可安全修改的字段，未知字段忽略。"""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, max_length=10_000)
    type: str | None = Field(default=None, max_length=64)
    tags: list[str] | None = None
    occurred_at: str | None = None  # ISO 8601


# ---------- 会话管理 ----------
@dataclass
class _Session:
    conversation: Conversation
    lock: threading.Lock = field(default_factory=threading.Lock)
    created_at: float = field(default_factory=time.time)
    last_used: float = field(default_factory=time.time)


class SessionStore:
    """session_id → Conversation 的内存会话表，带 TTL 惰性清理。"""

    def __init__(
        self,
        settings: Settings,
        provider: ModelProvider,
        registry: ToolRegistry,
        store: SQLiteEventStore,
        *,
        ttl_seconds: int = 86400,
    ) -> None:
        self._settings = settings
        self._provider = provider
        self._registry = registry
        self._store = store
        self._ttl = ttl_seconds
        self._sessions: dict[str, _Session] = {}
        self._guard = threading.Lock()

    def _new_conversation(self) -> Conversation:
        agent = build_agent(self._settings, self._registry, self._provider)
        conversation = Conversation(
            agent=agent,
            history_limit=self._settings.history_limit,
            event_store=self._store if self._settings.auto_record else None,
            auto_record=self._settings.auto_record,
        )
        if self._settings.hook_enabled:
            conversation.add_hook(log_turn_hook)
        return conversation

    def get(self, session_id: str, *, reset: bool = False) -> _Session:
        with self._guard:
            self._evict_expired()
            if reset or session_id not in self._sessions:
                self._sessions[session_id] = _Session(
                    conversation=self._new_conversation()
                )
            session = self._sessions[session_id]
            session.last_used = time.time()
            return session

    def count(self) -> int:
        with self._guard:
            self._evict_expired()
            return len(self._sessions)

    def _evict_expired(self) -> None:
        cutoff = time.time() - self._ttl
        expired = [k for k, s in self._sessions.items() if s.last_used < cutoff]
        for k in expired:
            del self._sessions[k]


class StripApiPrefixMiddleware:
    """纯 ASGI 中间件：把 /api/xxx 重写为 /xxx 再交给路由。

    前端统一以 /api 作为 base（与 Vite 开发代理一致），生产同源部署时由本中间件剥离前缀，
    这样前后端行为在开发/生产完全一致，无需改前端代码。
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] == "http" and scope["path"].startswith("/api/"):
            scope = dict(scope)
            scope["path"] = scope["path"][4:]  # 去掉 "/api"
            scope["raw_path"] = scope["path"].encode()
        await self.app(scope, receive, send)


@dataclass
class UserRuntime:
    """单个用户的隔离资源：事件库/指标库/诗词收藏/对话会话各自独立。"""

    event_store: SQLiteEventStore
    metric_store: SQLiteMetricStore
    poetry_service: PoetryService
    sessions: SessionStore


# ---------- 应用工厂 ----------
def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    provider = build_provider(settings)
    user_store = UserStore(settings.data_dir / "users.db", data_dir=settings.data_dir)

    # 按用户懒加载隔离资源（种子用户 rtt 的 data_dir 即 settings.data_dir，复用现有库）
    runtimes: dict[str, UserRuntime] = {}
    runtimes_guard = threading.Lock()

    def runtime_for(user: User) -> UserRuntime:
        with runtimes_guard:
            rt = runtimes.get(user.id)
            if rt is None:
                registry = build_default_registry()
                event_store = SQLiteEventStore(user.data_dir / settings.events_db)
                register_recall_tools(registry, event_store)
                metric_store = SQLiteMetricStore(user.data_dir / settings.metrics_db)
                poetry_service = PoetryService(PoetryStore(user.data_dir / "poetry.db"))
                rt = UserRuntime(
                    event_store=event_store,
                    metric_store=metric_store,
                    poetry_service=poetry_service,
                    sessions=SessionStore(settings, provider, registry, event_store),
                )
                runtimes[user.id] = rt
            return rt

    api_key = os.getenv("ASSISTANT_API_KEY_TOKEN", "").strip()
    cors_origins = [
        o.strip()
        for o in os.getenv("ASSISTANT_CORS_ORIGINS", "*").split(",")
        if o.strip()
    ]

    app = FastAPI(
        title="Personal Assistant API",
        version="0.1.0",
        description="个人助理对话接口：多终端会话隔离 + 工具调用 + 事件自动记录",
    )
    # Cookie 鉴权需要 allow_credentials=True；浏览器不允许 "*" 与 credentials 同用，
    # 因此跨域时必须配置明确域名。同源部署（Nginx 反代）不受 CORS 影响。
    allow_credentials = "*" not in cors_origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=allow_credentials,
        allow_methods=["POST", "GET", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-API-Key", "X-Client"],
    )
    # /api 前缀剥离：必须在路由匹配前生效，故用纯 ASGI 中间件包在最外层
    app.add_middleware(StripApiPrefixMiddleware)

    # 挂到 app.state，便于测试与运维检查
    app.state.settings = settings
    app.state.user_store = user_store
    app.state.provider = provider

    def require_key(x_api_key: str | None = Header(default=None)) -> None:
        if not api_key:
            # 未配置 token 时拒绝一切 /chat，避免误部署成公网裸奔
            raise HTTPException(status_code=503, detail="服务端未配置 API Token")
        if not x_api_key or not secrets.compare_digest(x_api_key, api_key):
            raise HTTPException(status_code=401, detail="无效或缺失的 API Key")

    def require_web_session(request: Request) -> User:
        """Web 前端鉴权：校验 httpOnly Cookie 里的 session token，返回当前用户。"""
        token = request.cookies.get(COOKIE_NAME)
        user = user_store.validate(token)
        if user is None:
            raise HTTPException(status_code=401, detail="未登录或会话已过期")
        return user

    def _run_chat(req: ChatRequest, rt: UserRuntime, *, scope: str) -> ChatResponse:
        """对话执行核心：/chat 与 /web/chat（BFF）共用；会话按用户隔离。"""
        scoped_id = f"{scope}::{req.session_id}"
        session = rt.sessions.get(scoped_id, reset=req.reset)
        with session.lock:
            try:
                result = session.conversation.run_turn(req.message)
            except Exception as exc:  # 模型错误翻译成简洁提示，不泄露堆栈
                name = type(exc).__name__
                text = str(exc).splitlines()[0][:200] if str(exc) else ""
                raise HTTPException(
                    status_code=502, detail=f"模型调用失败（{name}）：{text}"
                )
            session.last_used = time.time()
            return ChatResponse(
                reply=result.output,
                session_id=req.session_id,
                turn_count=session.conversation.turn_count,
                hook_notes=result.hook_notes,
            )

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            provider=provider.description,
            sessions=sum(rt.sessions.count() for rt in runtimes.values()),
        )

    @app.post("/chat", response_model=ChatResponse, dependencies=[Depends(require_key)])
    def chat(req: ChatRequest) -> ChatResponse:
        # 旧 API Key 端点：使用种子用户（owner）的数据空间，会话按 "apikey" 作用域隔离
        owner = user_store.get_owner()
        assert owner is not None  # _seed_owner 保证存在
        return _run_chat(req, runtime_for(owner), scope="apikey")

    # ---------- Web 鉴权 ----------
    SESSION_MAX_AGE = 7 * 86400

    def _set_session_cookie(response: Response, token: str) -> None:
        response.set_cookie(
            key=COOKIE_NAME,
            value=token,
            max_age=SESSION_MAX_AGE,
            httponly=True,
            samesite="lax",
            secure=os.getenv("ASSISTANT_WEB_COOKIE_SECURE", "").strip().lower()
            in {"1", "true", "yes", "on"},
            path="/",
        )

    @app.post("/web/login", response_model=LoginResponse, response_model_exclude_none=True)
    def web_login(
        req: LoginRequest,
        response: Response,
        x_client: str | None = Header(default=None),
    ) -> LoginResponse:
        """账号密码登录，成功下发 httpOnly Session Cookie。

        原生客户端（鸿蒙 @ohos.net.http 不自动管理 Cookie）可带 X-Client: native，
        此时响应体额外返回 token 供其自行保存；网页端响应体仍为 {"ok": true}。
        """
        result = user_store.authenticate(req.username, req.password)
        if result is None:
            raise HTTPException(status_code=401, detail="账号或密码错误")
        _user, token = result
        _set_session_cookie(response, token)
        if (x_client or "").strip().lower() == "native":
            return LoginResponse(ok=True, token=token)
        return LoginResponse(ok=True)

    @app.post("/web/register", response_model=LoginResponse, response_model_exclude_none=True)
    def web_register(
        req: LoginRequest,
        response: Response,
        x_client: str | None = Header(default=None),
    ) -> LoginResponse:
        """注册新账号并自动登录，数据落到该用户独立目录。"""
        try:
            _user, token = user_store.register(req.username, req.password)
        except UserError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        _set_session_cookie(response, token)
        if (x_client or "").strip().lower() == "native":
            return LoginResponse(ok=True, token=token)
        return LoginResponse(ok=True)

    @app.post("/web/logout", response_model=OkResponse)
    def web_logout(request: Request, response: Response) -> OkResponse:
        """登出：服务端吊销 token 并清除 Cookie。"""
        user_store.revoke(request.cookies.get(COOKIE_NAME))
        response.delete_cookie(key=COOKIE_NAME, path="/")
        return OkResponse(ok=True)

    @app.get("/web/session", response_model=SessionResponse)
    def web_session(request: Request) -> SessionResponse:
        """前端启动时探测登录态，返回是否已登录及当前用户名。"""
        user = user_store.validate(request.cookies.get(COOKIE_NAME))
        if user is None:
            return SessionResponse(authenticated=False)
        return SessionResponse(authenticated=True, username=user.username, is_owner=user.is_owner)

    # ---------- Web BFF（需登录） ----------
    # 对话不校验 X-API-Key，而是校验 Web Session Cookie；模型 key 始终留在服务端。
    @app.get("/web/bootstrap")
    def web_bootstrap(user: User = Depends(require_web_session)) -> dict:
        """首屏数据：事件档案 + 指标概览 + 推荐，全部只读且按用户隔离。"""
        rt = runtime_for(user)
        return build_bootstrap(rt.event_store, rt.metric_store)

    @app.post("/web/chat", response_model=ChatResponse)
    def web_chat(req: ChatRequest, user: User = Depends(require_web_session)) -> ChatResponse:
        """BFF 对话代理：服务端持有模型 key，前端只需登录 Cookie。"""
        return _run_chat(req, runtime_for(user), scope=f"user:{user.id}")

    @app.patch("/web/events/{event_id}")
    def web_update_event(
        event_id: str, req: EventPatchRequest, user: User = Depends(require_web_session)
    ) -> dict:
        """编辑事件档案：只更新显式传入的字段。"""
        store = runtime_for(user).event_store
        if store.get(event_id) is None:
            raise HTTPException(status_code=404, detail="事件不存在")
        patch = req.model_dump(exclude_none=True)
        if "occurred_at" in patch:
            from datetime import datetime

            try:
                ts = datetime.fromisoformat(patch["occurred_at"])
            except ValueError:
                raise HTTPException(status_code=400, detail="occurred_at 不是合法 ISO 8601 时间")
            # 手动改时间点：区间退化为该点，精度记为 minute，保持三项一致
            patch["occurred_at"] = ts
            patch["occurred_start"] = ts
            patch["occurred_end"] = ts
            patch["occurred_precision"] = "minute"
        if "tags" in patch:
            patch["tags"] = [str(t).strip() for t in patch["tags"] if str(t).strip()][:20]
        ok = store.update(event_id, patch)
        if not ok:
            raise HTTPException(status_code=404, detail="事件不存在")
        return {"ok": True}

    @app.delete("/web/events/{event_id}")
    def web_delete_event(event_id: str, user: User = Depends(require_web_session)) -> dict:
        """删除事件档案。"""
        if not runtime_for(user).event_store.delete(event_id):
            raise HTTPException(status_code=404, detail="事件不存在")
        return {"ok": True}

    # ---------- 诗词模块（需登录，收藏按用户隔离） ----------
    @app.get("/web/poetry/daily")
    def poetry_daily(user: User = Depends(require_web_session)) -> dict:
        """每日一首：按日期确定性选择，同一天全终端一致。"""
        return runtime_for(user).poetry_service.daily()

    @app.get("/web/poetry/search")
    def poetry_search(
        q: str = "", author: str = "", dynasty: str = "",
        user: User = Depends(require_web_session),
    ) -> dict:
        """按关键词/作者/朝代检索。"""
        return {"items": runtime_for(user).poetry_service.search(q=q, author=author, dynasty=dynasty)}

    @app.get("/web/poetry/feihualing")
    def poetry_feihualing(char: str = "", user: User = Depends(require_web_session)) -> dict:
        """飞花令：找出含指定字的诗句。"""
        return {"items": runtime_for(user).poetry_service.feihualing(char)}

    @app.get("/web/poetry/favorites")
    def poetry_favorites(user: User = Depends(require_web_session)) -> dict:
        """收藏列表。"""
        return {"items": runtime_for(user).poetry_service.favorites()}

    @app.get("/web/poetry/meta")
    def poetry_meta(user: User = Depends(require_web_session)) -> dict:
        """筛选项：作者列表、朝代列表、总数。"""
        svc = runtime_for(user).poetry_service
        return {
            "authors": svc.authors(),
            "dynasties": svc.dynasties(),
            "total": len(svc._by_id),
        }

    @app.get("/web/poetry/{poem_id}")
    def poetry_get(poem_id: str, user: User = Depends(require_web_session)) -> dict:
        p = runtime_for(user).poetry_service.get(poem_id)
        if p is None:
            raise HTTPException(status_code=404, detail="诗词不存在")
        return p

    @app.post("/web/poetry/{poem_id}/favorite")
    def poetry_favorite(poem_id: str, user: User = Depends(require_web_session)) -> dict:
        if not runtime_for(user).poetry_service.favorite(poem_id):
            raise HTTPException(status_code=404, detail="诗词不存在")
        return {"ok": True}

    @app.delete("/web/poetry/{poem_id}/favorite")
    def poetry_unfavorite(poem_id: str, user: User = Depends(require_web_session)) -> dict:
        runtime_for(user).poetry_service.unfavorite(poem_id)
        return {"ok": True}

    # ---------- 佳明数据刷新（后台定时 + 前台手动触发） ----------
    # 多用户佳明 Key 尚未实现：全局佳明 Key 属于 owner，暂仅 owner 可触发/查看；
    # 其他用户调用返回 403，前端据此提示「佳明同步暂仅主账号可用」。
    def _require_owner(user: User) -> None:
        if not user.is_owner:
            raise HTTPException(status_code=403, detail="佳明同步暂仅主账号可用")

    @app.post("/web/garmin/sync")
    def garmin_sync_now(user: User = Depends(require_web_session)) -> dict:
        """手动触发一次佳明同步：后台线程执行，立即返回，前端轮询 /web/garmin/sync/status。"""
        _require_owner(user)
        return trigger_garmin_sync(settings)

    @app.get("/web/garmin/sync/status")
    def garmin_sync_get_status(user: User = Depends(require_web_session)) -> dict:
        """返回最近一次同步状态（running/摘要/错误/次数）。"""
        _require_owner(user)
        return garmin_sync_status()

    # 每日 03:00（北京时间）后台定时同步：纯服务端线程，前台不参与调度
    if os.getenv("ASSISTANT_GARMIN_SCHEDULER", "1").strip().lower() not in {"0", "false", "off"}:
        start_garmin_scheduler(settings)

    # ---------- 同源静态托管（前端） ----------
    # 放在所有 API 路由之后，作为兜底；/api 前缀已被中间件剥离，不会误命中。
    web_dist = Path(
        os.getenv("ASSISTANT_WEB_DIST")
        or str(Path(__file__).resolve().parents[2] / "web" / "dist")
    )

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str) -> FileResponse:
        """托管 Vue 构建产物；未知路径回退到 index.html（SPA）。"""
        if not web_dist.is_dir():
            raise HTTPException(status_code=404, detail="前端未构建")
        candidate = (web_dist / full_path).resolve()
        # 防目录穿越：只允许访问 web_dist 内的文件
        if candidate.is_file() and candidate.is_relative_to(web_dist.resolve()):
            return FileResponse(candidate)
        index = web_dist / "index.html"
        if index.is_file():
            return FileResponse(index)
        raise HTTPException(status_code=404, detail="前端入口不存在")

    return app


app = create_app()


def run() -> None:
    """控制台入口：uvicorn 启动 HTTP 服务。"""
    import uvicorn

    host = os.getenv("ASSISTANT_API_HOST", "0.0.0.0")
    port = int(os.getenv("ASSISTANT_API_PORT", "8000"))
    uvicorn.run("assistant.api:app", host=host, port=port, log_level="info")
