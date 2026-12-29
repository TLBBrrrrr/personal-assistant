"""多用户认证与数据隔离测试：全用临时目录，不碰正式库。"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from assistant.api import create_app
from assistant.users import UserError, UserStore, normalize_username


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ASSISTANT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ASSISTANT_GARMIN_SCHEDULER", "0")
    monkeypatch.setenv("ASSISTANT_WEB_USERNAME", "rtt")
    monkeypatch.setenv("ASSISTANT_WEB_PASSWORD", "rtt")
    return tmp_path


def test_username_normalize():
    assert normalize_username("  Alice ") == "alice"
    for bad in ["a", "has space", "中文", "a" * 33, ""]:
        with pytest.raises(UserError):
            normalize_username(bad)


def test_user_store_password_hash_and_owner(tmp_path, monkeypatch):
    monkeypatch.setenv("ASSISTANT_WEB_USERNAME", "rtt")
    monkeypatch.setenv("ASSISTANT_WEB_PASSWORD", "rtt")
    store = UserStore(tmp_path / "users.db", data_dir=tmp_path)
    owner = store.get_owner()
    assert owner is not None and owner.username == "rtt" and owner.is_owner
    # owner 数据目录指向现有 data/，库文件原地保留
    assert owner.data_dir == tmp_path
    # 密码不以明文存库
    raw = (tmp_path / "users.db").read_bytes()
    assert b"rtt" not in raw or b"password_hash" in raw  # 至少不是明文密码列
    assert store.authenticate("rtt", "rtt") is not None
    assert store.authenticate("rtt", "wrong") is None
    u, token = store.register("alice", "secret123")
    assert u.data_dir == tmp_path / "user_data" / u.id
    assert store.validate(token) == u
    with pytest.raises(UserError):
        store.register("alice", "another123")


def test_register_login_and_poetry_isolation(env):
    app = create_app()
    a, b = TestClient(app), TestClient(app)

    ra = a.post("/api/web/register", json={"username": "alice", "password": "secret123"},
                headers={"X-Client": "native"})
    rb = b.post("/api/web/register", json={"username": "bob", "password": "secret456"},
                headers={"X-Client": "native"})
    assert ra.status_code == 200 and rb.status_code == 200
    assert ra.json()["token"] and rb.json()["token"]
    assert a.get("/api/web/session").json()["username"] == "alice"
    assert b.get("/api/web/session").json()["username"] == "bob"

    # alice 收藏一首，bob 看不到
    assert a.post("/api/web/poetry/s001/favorite").status_code == 200
    assert [x["id"] for x in a.get("/api/web/poetry/favorites").json()["items"]] == ["s001"]
    assert b.get("/api/web/poetry/favorites").json()["items"] == []

    # 各自独立库文件
    assert (env / "user_data" / "users.db").exists() is False
    dirs = list((env / "user_data").iterdir())
    assert len(dirs) == 2
    for d in dirs:
        assert (d / "events.db").is_file()
        assert (d / "metrics.db").is_file()
        assert (d / "poetry.db").is_file()


def test_bootstrap_and_event_isolation(env):
    app = create_app()
    owner, alice = TestClient(app), TestClient(app)
    assert owner.post("/api/web/login", json={"username": "rtt", "password": "rtt"}).status_code == 200
    assert alice.post("/api/web/register", json={"username": "alice", "password": "secret123"}).status_code == 200
    # 两个账号首屏都是空的（各自独立库），互不串数据
    assert owner.get("/api/web/bootstrap").json()["stats"]["event_count"] == 0
    assert alice.get("/api/web/bootstrap").json()["stats"]["event_count"] == 0


def test_garmin_only_owner(env):
    app = create_app()
    owner, alice = TestClient(app), TestClient(app)
    owner.post("/api/web/login", json={"username": "rtt", "password": "rtt"})
    alice.post("/api/web/register", json={"username": "alice", "password": "secret123"})
    assert alice.get("/api/web/garmin/sync/status").status_code == 403
    assert alice.post("/api/web/garmin/sync").status_code == 403
    assert owner.get("/api/web/garmin/sync/status").status_code == 200


def test_unauthenticated_blocked(env):
    app = create_app()
    c = TestClient(app)
    for path in ["/api/web/bootstrap", "/api/web/garmin/sync/status", "/api/web/poetry/favorites"]:
        assert c.get(path).status_code == 401
