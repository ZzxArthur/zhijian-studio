import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from fastapi.testclient import TestClient

from pipeline.cli import DB, DEFAULTS
from pipeline.storage import connect, move_metrics
from pipeline.web.app import app

DAY = "2026-01-07"
REV = "192344-217563"
OLD = f"{DAY}~{REV}"
BASE = "/api/metrics"
XHS = f"{BASE}/{DAY}/xiaohongshu"
WECHAT = f"{BASE}/{DAY}/wechat"


@pytest.fixture
def client(monkeypatch):
    with TemporaryDirectory(dir=Path.cwd()) as tmp, monkeypatch.context() as local:
        local.chdir(tmp)
        day = Path("outputs") / DAY
        for folder, style in [(day, "vinyl"), (day / "versions" / REV, "postcard")]:
            folder.mkdir(parents=True)
            shutil.copy(DEFAULTS / "nostalgia.json", folder / "draft.json")
            sources = {"day": DAY, "mock": False, "style": style, "news": [], "vault": None}
            (folder / "sources.json").write_text(json.dumps(sources))
            (folder / "article.md").write_text("一篇文章", encoding="utf-8")
        with TestClient(app) as test_client:
            yield test_client


def test_metric_crud_and_archive(client):
    assert client.get(XHS).status_code == 404
    assert client.get(f"{BASE}/{DAY}").json() == {}
    draft = {"status": "draft", "likes": 0, "notes": "等明早再看收藏"}
    assert client.put(XHS, json=draft).json()["published_at"] is None
    assert client.get(f"{BASE}/stats").json()["total"] == 0
    data = {
        **draft,
        "status": "published",
        "published_at": "2026-01-08T00:15:00Z",
        "views": 120,
        "collects": 3,
        "follows": 2,
        "comments": 7,
    }
    saved = client.put(XHS, json=data).json()
    assert saved["published_at"] == "2026-01-08T08:15:00+08:00"
    assert saved["published_style"] == "vinyl" and saved["updated_at"]
    assert client.get(XHS).json() == saved
    assert client.get(f"/api/outputs/{DAY}").json()["metrics"] == {"xiaohongshu": saved}
    assert client.get("/api/outputs").json()[0]["metrics"]["xiaohongshu"] == saved
    assert client.get(f"{BASE}/{OLD}").json() == {}
    changed = client.put(XHS, json={"status": "published", "likes": 6}).json()
    assert changed["likes"] == 6 and changed["published_at"] == saved["published_at"]
    assert client.put(WECHAT, json=draft).status_code == 200
    assert client.delete(XHS).status_code == 204
    assert client.get(XHS).status_code == client.delete(XHS).status_code == 404
    assert list(client.get(f"{BASE}/{DAY}").json()) == ["wechat"]


def test_invalid_values_and_unknown_archives(client):
    for body in (
        {"views": -1},
        {"comments": 1.2},
        {"likes": True},
        {"published_at": "2026-02-30"},
        {"status": "unknown"},
        {"issue_id": OLD},
    ):
        assert client.put(XHS, json=body).status_code == 422
    assert client.get(f"{BASE}/stats?platform=unknown").status_code == 422
    assert client.put(f"{BASE}/{DAY}/unknown", json={}).status_code == 422
    assert client.put(f"{BASE}/2025-01-01/wechat", json={}).status_code == 404
    assert client.get(f"{BASE}/{DAY}").json() == {}


def test_stats_by_platform_mode_and_published_template(client):
    earlier = XHS.replace(DAY, OLD)
    client.put(earlier, json={"status": "published", "views": 60, "likes": 8, "follows": 2})
    client.put(WECHAT, json={"status": "published", "views": 800})
    current = {"status": "published", "views": 120, "likes": 0, "collects": 6}
    assert client.put(XHS, json=current).json()["published_at"]
    # 改绘同一期的卡片后继续补录，统计仍应归在原先发布的模板。
    path = Path("outputs") / DAY / "sources.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "style": "pixel"}))
    assert client.put(XHS, json=current).json()["published_style"] == "vinyl"
    stats = client.get(f"{BASE}/stats?platform=xiaohongshu").json()
    assert stats["total"] == 2
    assert stats["by_style"]["vinyl"]["averages"]["views"] == 120
    assert stats["by_style"]["postcard"]["averages"]["views"] == 60
    mode = stats["by_mode"]["nostalgia"]
    assert mode["averages"] == {
        "views": 90,
        "likes": 4,
        "collects": 6,
        "comments": None,
        "follows": 2,
    }
    assert mode["samples"] == {"views": 2, "likes": 2, "collects": 1, "comments": 0, "follows": 1}
    assert {row["id"] for row in stats["items"]} == {DAY, OLD}
    assert client.get(f"{BASE}/stats?platform=wechat").json()["overall"]["averages"]["views"] == 800
    reverted = client.put(XHS, json={"status": "draft", "views": 120}).json()
    assert reverted["published_at"] is reverted["published_style"] is None
    assert client.get(f"{BASE}/stats").json()["total"] == 1
    assert client.put(XHS, json=current).json()["published_style"] == "pixel"


def test_publishing_again_moves_both_platforms(client):
    client.put(XHS, json={"status": "published", "likes": 1})
    client.put(WECHAT, json={"status": "draft", "notes": "待校对"})
    with closing(connect(DB)) as db:
        move_metrics(db, DAY, OLD)
    assert client.get(f"{BASE}/{DAY}").json() == {}
    prior = client.get(f"{BASE}/{OLD}").json()
    assert prior["xiaohongshu"]["likes"] == 1
    assert prior["wechat"]["notes"] == "待校对"
    assert client.get(f"{BASE}/stats").json()["items"][0]["id"] == OLD


def test_upgrade_existing_metrics_preserves_both_platforms():
    with TemporaryDirectory(dir=Path.cwd()) as tmp:
        path = Path(tmp) / "vault.db"
        with closing(sqlite3.connect(path)) as legacy, legacy:
            legacy.execute("""
                CREATE TABLE publish_metrics (
                    issue_id TEXT NOT NULL, platform TEXT NOT NULL, status TEXT NOT NULL,
                    published_at TEXT, published_style TEXT, views INTEGER, likes INTEGER,
                    collects INTEGER, comments INTEGER, follows INTEGER,
                    notes TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL,
                    PRIMARY KEY (issue_id, platform)
                )
            """)
            legacy.executemany(
                """INSERT INTO publish_metrics
                   (issue_id,platform,status,comments,collects,notes,updated_at)
                   VALUES (?,?,'draft',8,3,'改下结尾',?)""",
                [(DAY, platform, DAY) for platform in ("xiaohongshu", "wechat")],
            )
        # 重启后再次连接也不会重置旧数据或新增字段。
        with closing(connect(path)) as db, db:
            assert db.execute("SELECT count(*) FROM publish_metrics").fetchone()[0] == 2
            assert (
                db.execute(
                    "SELECT count(*) FROM publish_metrics WHERE wows IS NULL AND shares IS NULL"
                ).fetchone()[0]
                == 2
            )
            db.execute("UPDATE publish_metrics SET wows=4, shares=0 WHERE platform='wechat'")
        with closing(connect(path)) as db:
            row = db.execute(
                "SELECT wows,shares,comments,collects,notes FROM publish_metrics WHERE platform='wechat'"
            ).fetchone()
            assert tuple(row) == (4, 0, 8, 3, "改下结尾")


def test_wechat_counters_are_independent(client):
    for bad in [{"wows": -1}, {"shares": 0.1}, {"wows": True}]:
        assert client.put(WECHAT, json=bad).status_code == 422
    for key in ("wows", "shares"):
        assert client.put(XHS, json={key: 0}).status_code == 422
    client.put(XHS, json={"status": "published", "views": 999})
    data = {"status": "published", "views": 120, "comments": 8, "collects": 3, "follows": 9}
    assert client.put(WECHAT, json=data).status_code == 200
    changed = client.put(WECHAT, json={"wows": 11, "shares": 6}).json()
    assert changed["comments"] == 8 and changed["collects"] == 3 and changed["follows"] == 9
    assert client.get(WECHAT).json() == changed
    # 旧表单没有在看和转发字段，再次保存不会抹掉这两项。
    assert client.put(WECHAT, json=data).json()["wows"] == 11
    client.put(WECHAT.replace(DAY, OLD), json={"status": "published", "wows": 0})
    stats = client.get(f"{BASE}/stats?platform=wechat").json()
    assert stats["overall"]["averages"]["wows"] == 5.5
    assert stats["by_mode"]["nostalgia"]["averages"]["shares"] == 6
    assert stats["by_mode"]["nostalgia"]["samples"]["shares"] == 1
    assert stats["by_style"]["vinyl"]["averages"]["wows"] == 11
    assert stats["by_style"]["postcard"]["averages"]["shares"] is None
    assert client.put(WECHAT, json={"wows": None}).json()["wows"] is None
    assert client.delete(WECHAT).status_code == 204
    assert client.get(WECHAT).status_code == 404
    xhs = client.get(f"{BASE}/stats").json()["overall"]["averages"]
    assert xhs["views"] == 999 and "wows" not in xhs and "shares" not in xhs


def test_mark_published_only_updates_xhs_status(client):
    draft = {"views": 0, "likes": 14, "comments": 6, "collects": 7, "follows": 3, "notes": "待核对"}
    client.put(XHS, json=draft)
    wechat = client.put(WECHAT, json={"wows": 5, "notes": "独立记录"}).json()
    first = client.post(XHS + "/publish").json()
    assert first["status"] == "published" and first["published_style"] == "vinyl"
    assert first["published_at"] and all(first[key] == value for key, value in draft.items())
    again = client.post(XHS + "/publish").json()
    assert again["published_at"] == first["published_at"]
    assert client.get(WECHAT).json() == wechat
    # 未登记过的历史版本也可以直接标记，不继承当前稿的数据。
    old = client.post(XHS.replace(DAY, OLD) + "/publish").json()
    assert old["published_style"] == "postcard" and old["likes"] is None
