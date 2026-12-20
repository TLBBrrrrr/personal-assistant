"""诗词模块测试：内置库、每日一首确定性、检索、飞花令、收藏。"""
from datetime import date

from assistant.poetry import POEMS, PoetryService, PoetryStore


def make_service(tmp_path):
    return PoetryService(PoetryStore(tmp_path / "poetry.db"))


def test_library_integrity():
    assert len(POEMS) >= 80
    ids = [p["id"] for p in POEMS]
    assert len(ids) == len(set(ids))
    required = {"id", "title", "author", "dynasty", "content",
                "translation", "appreciation", "tags"}
    for p in POEMS:
        assert required.issubset(p.keys())
        assert p["content"].strip()


def test_daily_deterministic(tmp_path):
    svc = make_service(tmp_path)
    d = date(2026, 12, 21)
    a = svc.daily(d)
    b = svc.daily(d)
    assert a["id"] == b["id"]
    # 换天会变（库多篇时）
    assert svc.daily(date(2026, 12, 22))["id"] != a["id"]


def test_search_by_keyword_author_dynasty(tmp_path):
    svc = make_service(tmp_path)
    assert any("明月" in p["content"] for p in svc.search(q="明月"))
    assert all(p["author"] == "李白" for p in svc.search(author="李白"))
    assert all(p["dynasty"] == "宋" for p in svc.search(dynasty="宋"))
    assert svc.search(q="绝对不存在的字眼xyz") == []


def test_feihualing(tmp_path):
    svc = make_service(tmp_path)
    res = svc.feihualing("月")
    assert res
    for item in res:
        assert all("月" in line for line in item["lines"])
    assert svc.feihualing("ab") == []  # 非单字


def test_favorites(tmp_path):
    svc = make_service(tmp_path)
    pid = POEMS[0]["id"]
    assert svc.favorites() == []
    assert svc.favorite(pid) is True
    assert svc.favorite(pid) is False  # 重复收藏
    assert [p["id"] for p in svc.favorites()] == [pid]
    assert svc.get(pid)["favorited"] is True
    assert svc.unfavorite(pid) is True
    assert svc.favorites() == []


def test_favorite_unknown_poem(tmp_path):
    svc = make_service(tmp_path)
    assert svc.favorite("not-exist") is False
    assert svc.get("not-exist") is None


def test_meta(tmp_path):
    svc = make_service(tmp_path)
    assert "李白" in svc.authors()
    assert "唐" in svc.dynasties()
