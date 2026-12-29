"""多用户账号与会话管理（独立 users.db，不碰 events/metrics/poetry 库）。

设计要点：
- 密码用 PBKDF2-HMAC-SHA256 + 随机盐哈希，绝不存明文；标准库实现，无新依赖。
- 每个用户有独立 data_dir：
  - 种子用户（环境变量 ASSISTANT_WEB_USERNAME，默认 rtt）的 data_dir 直接指向
    settings.data_dir，即现有 events.db / metrics.db / poetry.db 原地保留，历史零迁移。
  - 新注册用户分到 data/user_data/<uid>/，各自独立库文件。
- token → user 会话放内存，TTL 7 天并滑动续期（与原 WebAuth 一致）；服务重启失效。
- 用户名规范化为小写、去首尾空格，仅允许字母数字下划线连字符点，2~32 字符。
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

COOKIE_NAME = "pa_session"
SESSION_TTL_SECONDS = 7 * 86400
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{2,32}$")
_PBKDF2_ROUNDS = 200_000


@dataclass(frozen=True)
class User:
    id: str
    username: str
    data_dir: Path
    is_owner: bool = False  # 种子用户：拥有全局佳明 Key（后续多用户佳明改造前专用）


class UserError(ValueError):
    """注册/登录输入错误（用户名非法、已存在、密码错误等）。"""


def _hash_password(password: str, salt: bytes) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ROUNDS)
    return dk.hex()


def _verify_password(password: str, salt_hex: str, digest: str) -> bool:
    salt = bytes.fromhex(salt_hex)
    return hmac.compare_digest(_hash_password(password, salt), digest)


def normalize_username(raw: str) -> str:
    name = (raw or "").strip().lower()
    if not _USERNAME_RE.match(name):
        raise UserError("账号需为 2~32 位字母、数字、下划线、点或连字符")
    return name


class UserStore:
    """用户账号表 + 内存会话。线程安全。"""

    def __init__(self, db_path: str | Path, *, data_dir: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._root_data_dir = Path(data_dir)
        self._sessions: dict[str, tuple[str, float]] = {}  # token -> (user_id, last_used)
        self._guard = threading.RLock()
        self._init_db()
        self._seed_owner()

    def _connect(self) -> sqlite3.Connection:
        c = sqlite3.connect(str(self._db_path))
        c.row_factory = sqlite3.Row
        return c

    def _init_db(self) -> None:
        with self._connect() as c:
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id           TEXT PRIMARY KEY,
                    username     TEXT NOT NULL UNIQUE,
                    salt         TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    data_dir     TEXT NOT NULL,
                    is_owner     INTEGER NOT NULL DEFAULT 0,
                    created_at   TEXT NOT NULL
                )
                """
            )

    def _seed_owner(self) -> None:
        """首次部署时把环境变量里的账号写成种子用户，数据目录指向现有 data/。"""
        name = normalize_username(os.getenv("ASSISTANT_WEB_USERNAME", "rtt"))
        password = os.getenv("ASSISTANT_WEB_PASSWORD", "rtt")
        with self._guard, self._connect() as c:
            row = c.execute("SELECT 1 FROM users WHERE username = ?", (name,)).fetchone()
            if row is not None:
                return
            salt = secrets.token_bytes(16)
            c.execute(
                "INSERT INTO users (id, username, salt, password_hash, data_dir, is_owner, created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (
                    "owner",
                    name,
                    salt.hex(),
                    _hash_password(password, salt),
                    str(self._root_data_dir),
                    1,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    @staticmethod
    def _row_to_user(row: sqlite3.Row) -> User:
        return User(
            id=row["id"],
            username=row["username"],
            data_dir=Path(row["data_dir"]),
            is_owner=bool(row["is_owner"]),
        )

    def _get_by_username(self, c: sqlite3.Connection, name: str) -> sqlite3.Row | None:
        return c.execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()

    def _get_by_id(self, c: sqlite3.Connection, uid: str) -> sqlite3.Row | None:
        return c.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()

    def register(self, raw_username: str, password: str) -> tuple[User, str]:
        """注册并返回 (User, token)；用户名重复或密码过短抛 UserError。"""
        name = normalize_username(raw_username)
        if len(password) < 6:
            raise UserError("密码至少 6 位")
        with self._guard, self._connect() as c:
            if self._get_by_username(c, name) is not None:
                raise UserError("账号已存在，请直接登录")
            uid = "u_" + secrets.token_hex(8)
            user_dir = self._root_data_dir / "user_data" / uid
            user_dir.mkdir(parents=True, exist_ok=True)
            salt = secrets.token_bytes(16)
            c.execute(
                "INSERT INTO users (id, username, salt, password_hash, data_dir, is_owner, created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (
                    uid,
                    name,
                    salt.hex(),
                    _hash_password(password, salt),
                    str(user_dir),
                    0,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            row = self._get_by_id(c, uid)
        assert row is not None
        user = self._row_to_user(row)
        return user, self._issue(user.id)

    def authenticate(self, raw_username: str, password: str) -> tuple[User, str] | None:
        """校验账号密码，成功返回 (User, token)，失败返回 None。"""
        try:
            name = normalize_username(raw_username)
        except UserError:
            return None
        with self._guard, self._connect() as c:
            row = self._get_by_username(c, name)
            if row is None:
                return None
            ok = _verify_password(password, row["salt"], row["password_hash"])
            if not ok:
                return None
            user = self._row_to_user(row)
        return user, self._issue(user.id)

    def _issue(self, uid: str) -> str:
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc).timestamp()
        with self._guard:
            self._evict_expired(now)
            self._sessions[token] = (uid, now)
        return token

    def validate(self, token: str | None) -> User | None:
        """校验 token 并滑动续期，返回 User 或 None。"""
        if not token:
            return None
        now = datetime.now(timezone.utc).timestamp()
        with self._guard:
            entry = self._sessions.get(token)
            if entry is None:
                return None
            uid, last = entry
            if now - last > SESSION_TTL_SECONDS:
                del self._sessions[token]
                return None
            self._sessions[token] = (uid, now)
        with self._connect() as c:
            row = self._get_by_id(c, uid)
            return self._row_to_user(row) if row is not None else None

    def revoke(self, token: str | None) -> None:
        if not token:
            return
        with self._guard:
            self._sessions.pop(token, None)

    def _evict_expired(self, now: float) -> None:
        expired = [t for t, (_, last) in self._sessions.items() if now - last > SESSION_TTL_SECONDS]
        for t in expired:
            del self._sessions[t]

    def get_owner(self) -> User | None:
        with self._connect() as c:
            row = c.execute("SELECT * FROM users WHERE is_owner = 1 LIMIT 1").fetchone()
            return self._row_to_user(row) if row is not None else None

    def count(self) -> int:
        with self._connect() as c:
            return int(c.execute("SELECT COUNT(*) FROM users").fetchone()[0])
