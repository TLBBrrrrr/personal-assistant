"""Web 前端账号密码鉴权：Cookie + 内存 Session。

设计要点：
- 账号密码来自环境变量，默认均为 rtt（仅用于初始部署，务必修改）。
- 凭据用 secrets.compare_digest 恒定时间比对，避免时序侧信道。
- 登录成功签发随机 token，写入 httpOnly Cookie，前端 JS 读不到。
- Session 在内存，服务重启失效（与对话会话一致）；带 TTL 与滑动续期。
- SameSite=Lax 防跨站携带；生产 HTTPS 时需设 ASSISTANT_WEB_COOKIE_SECURE=true。
"""

from __future__ import annotations

import os
import secrets
import threading
import time

COOKIE_NAME = "pa_session"


class WebAuth:
    """账号密码校验与 Cookie Session 管理（线程安全）。"""

    def __init__(
        self,
        username: str | None = None,
        password: str | None = None,
        *,
        ttl_seconds: int = 7 * 86400,
    ) -> None:
        self._username = (
            username
            if username is not None
            else os.getenv("ASSISTANT_WEB_USERNAME", "rtt").strip()
        )
        self._password = (
            password
            if password is not None
            else os.getenv("ASSISTANT_WEB_PASSWORD", "rtt")
        )
        self._ttl = ttl_seconds
        self._sessions: dict[str, float] = {}
        self._guard = threading.Lock()

    def authenticate(self, username: str, password: str) -> str | None:
        """校验账号密码，成功返回 session token，失败返回 None。"""
        # 两项都算，避免账号正确与否造成比对耗时差异
        ok_user = secrets.compare_digest(username, self._username)
        ok_pass = secrets.compare_digest(password, self._password)
        if not (ok_user and ok_pass):
            return None
        token = secrets.token_urlsafe(32)
        with self._guard:
            self._evict_expired()
            self._sessions[token] = time.time()
        return token

    def validate(self, token: str | None) -> bool:
        """校验 token 有效并滑动续期。"""
        if not token:
            return False
        with self._guard:
            last = self._sessions.get(token)
            if last is None:
                return False
            if time.time() - last > self._ttl:
                del self._sessions[token]
                return False
            self._sessions[token] = time.time()
            return True

    def revoke(self, token: str | None) -> None:
        if not token:
            return
        with self._guard:
            self._sessions.pop(token, None)

    def session_count(self) -> int:
        with self._guard:
            self._evict_expired()
            return len(self._sessions)

    def _evict_expired(self) -> None:
        cutoff = time.time() - self._ttl
        for token in [k for k, v in self._sessions.items() if v < cutoff]:
            del self._sessions[token]

    @staticmethod
    def cookie_secure() -> bool:
        """生产 HTTPS 时设为 true，本地 HTTP 保持 false。"""
        return os.getenv("ASSISTANT_WEB_COOKIE_SECURE", "").strip().lower() in {
            "1", "true", "yes", "on",
        }
