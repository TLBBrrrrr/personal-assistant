"""HTTP API 测试：鉴权、会话隔离、工具调用、错误处理。"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from assistant.api import create_app
from assistant.config import Settings


@pytest.fixture
def api_key(monkeypatch):
    key = "test-secret-key"
    monkeypatch.setenv("ASSISTANT_API_KEY_TOKEN", key)
    monkeypatch.setenv("ASSISTANT_PROVIDER", "test")
    return key


def _client(tmp_path, monkeypatch):
    monkeypatch.setenv("ASSISTANT_DATA_DIR", str(tmp_path))
    settings = Settings.from_env()
    return TestClient(create_app(settings))


def test_health_public(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert "sessions" in r.json()


def test_chat_requires_key(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    r = client.post("/chat", json={"message": "你好"})
    assert r.status_code in (401, 503)


def test_chat_wrong_key(tmp_path, monkeypatch, api_key):
    client = _client(tmp_path, monkeypatch)
    r = client.post(
        "/chat", json={"message": "你好"}, headers={"X-API-Key": "wrong"}
    )
    assert r.status_code == 401


def test_chat_ok(tmp_path, monkeypatch, api_key):
    client = _client(tmp_path, monkeypatch)
    r = client.post(
        "/chat",
        json={"message": "你好", "session_id": "s1"},
        headers={"X-API-Key": api_key},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["session_id"] == "s1"
    assert isinstance(data["reply"], str) and data["reply"]
    assert data["turn_count"] >= 1


def test_sessions_isolated(tmp_path, monkeypatch, api_key):
    client = _client(tmp_path, monkeypatch)
    h = {"X-API-Key": api_key}
    client.post("/chat", json={"message": "第一轮", "session_id": "a"}, headers=h)
    client.post("/chat", json={"message": "第二轮", "session_id": "a"}, headers=h)
    r2a = client.post(
        "/chat", json={"message": "第三轮", "session_id": "a"}, headers=h
    ).json()
    r2b = client.post(
        "/chat", json={"message": "另一终端", "session_id": "b"}, headers=h
    ).json()
    assert r2a["turn_count"] == 3
    assert r2b["turn_count"] == 1


def test_reset_session(tmp_path, monkeypatch, api_key):
    client = _client(tmp_path, monkeypatch)
    h = {"X-API-Key": api_key}
    client.post("/chat", json={"message": "旧会话", "session_id": "x"}, headers=h)
    r = client.post(
        "/chat",
        json={"message": "重新开始", "session_id": "x", "reset": True},
        headers=h,
    ).json()
    assert r["turn_count"] == 1


# ---------- Web 鉴权 ----------
def _login(client, username="rtt", password="rtt"):
    return client.post("/web/login", json={"username": username, "password": password})


def test_login_default_credentials(tmp_path, monkeypatch):
    """默认账号密码 rtt/rtt 登录成功，下发 httpOnly Cookie。"""
    client = _client(tmp_path, monkeypatch)
    r = _login(client)
    assert r.status_code == 200
    assert r.json()["ok"] is True
    cookie = r.cookies.get("pa_session")
    assert cookie and len(cookie) > 20
    # 检查 httpOnly 属性
    set_cookie = r.headers.get("set-cookie", "")
    assert "httponly" in set_cookie.lower()
    assert "samesite=lax" in set_cookie.lower()


def test_login_wrong_credentials(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    assert _login(client, "rtt", "wrong").status_code == 401
    assert _login(client, "admin", "rtt").status_code == 401


def test_web_endpoints_require_login(tmp_path, monkeypatch):
    """未登录访问 /web/* 返回 401。"""
    client = _client(tmp_path, monkeypatch)
    assert client.get("/web/bootstrap").status_code == 401
    assert client.post("/web/chat", json={"message": "你好"}).status_code == 401


def test_session_probe(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    assert client.get("/web/session").json()["authenticated"] is False
    _login(client)
    assert client.get("/web/session").json()["authenticated"] is True


def test_logout(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    _login(client)
    assert client.get("/web/bootstrap").status_code == 200
    r = client.post("/web/logout")
    assert r.status_code == 200
    assert client.get("/web/bootstrap").status_code == 401


def test_web_bootstrap_after_login(tmp_path, monkeypatch):
    """登录后首屏数据返回约定的四个字段。"""
    client = _client(tmp_path, monkeypatch)
    _login(client)
    r = client.get("/web/bootstrap")
    assert r.status_code == 200
    data = r.json()
    assert set(data) >= {"events", "recommendations", "metrics", "stats"}
    assert isinstance(data["events"], list)
    assert isinstance(data["recommendations"], list)
    assert isinstance(data["metrics"], list)


def test_web_chat_after_login(tmp_path, monkeypatch):
    """登录后 BFF 对话可用，前端不传 X-API-Key。"""
    client = _client(tmp_path, monkeypatch)
    _login(client)
    r = client.post("/web/chat", json={"message": "你好", "session_id": "web-1"})
    assert r.status_code == 200
    data = r.json()
    assert data["session_id"] == "web-1"
    assert isinstance(data["reply"], str) and data["reply"]



# ---------- 事件档案编辑/删除 ----------
def test_event_update_requires_login(tmp_path, monkeypatch):
    """未登录不能编辑事件。"""
    client = _client(tmp_path, monkeypatch)
    assert client.patch("/web/events/abc", json={"title": "改"}).status_code == 401
    assert client.delete("/web/events/abc").status_code == 401


def test_event_update_and_delete(tmp_path, monkeypatch):
    """登录后编辑标题/内容/标签，再删除，全程走事件库。"""
    from datetime import datetime

    from assistant.models import Event
    from assistant.recall import SQLiteEventStore

    store = SQLiteEventStore(tmp_path / "events.db")
    now = datetime.now().astimezone()
    eid = store.add(Event(
        id="", occurred_at=now, recorded_at=now, source="dialogue",
        type="experience", title="原标题", content="原内容", tags=["旧"],
    ))

    client = _client(tmp_path, monkeypatch)
    _login(client)

    r = client.patch(f"/web/events/{eid}", json={
        "title": "新标题", "content": "新内容", "tags": ["工作", "会议"],
    })
    assert r.status_code == 200
    got = store.get(eid)
    assert got.title == "新标题"
    assert got.content == "新内容"
    assert got.tags == ["工作", "会议"]

    r = client.patch(f"/web/events/{eid}", json={"occurred_at": "not-a-date"})
    assert r.status_code == 400

    r = client.delete(f"/web/events/{eid}")
    assert r.status_code == 200
    assert store.get(eid) is None

    assert client.delete(f"/web/events/{eid}").status_code == 404
    assert client.patch(f"/web/events/{eid}", json={"title": "x"}).status_code == 404
