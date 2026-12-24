from contextlib import closing
from datetime import datetime
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import httpx
import pytest
from fastapi.testclient import TestClient

from pipeline.cli import DB, DEFAULTS
from pipeline.radar import get_radar_item
from pipeline.storage import TZ, connect
from pipeline.web.app import app


@pytest.fixture
def radar(monkeypatch):
    with TemporaryDirectory(dir=Path.cwd()) as temp, monkeypatch.context() as scope:
        scope.chdir(temp)
        Path("config").mkdir()
        copyfile(DEFAULTS / "sources.yaml", "config/sources.yaml")
        with TestClient(app) as client:
            yield client


def mock_sources(monkeypatch, handle):
    client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: client(transport=httpx.MockTransport(handle), **kw)
    )


def test_reddit_body_score_and_filters(radar, monkeypatch):
    stamp = int(datetime.now(TZ).timestamp())
    body = "ShowER " + "first line.\n" * 200
    seen = []
    monkeypatch.setenv("REDDIT_USER_AGENT", "desktop:example.radar:v1.0 (by /u/example)")

    def handle(request):
        seen.append((request.url, request.headers["user-agent"]))
        posts = [
            {"title": "Unusual observation", "selftext": body, "score": 301},
            {"title": "Question", "selftext": "shower", "score": 0},
            {"title": "Shower", "selftext": "BLOCKED"},
            {"title": "Other"},
        ]
        return httpx.Response(
            200,
            json={
                "data": {
                    "children": [
                        {
                            "data": {
                                **post,
                                "permalink": f"/r/test/comments/{i}/",
                                "created_utc": stamp,
                                "url": "https://external.example/article",
                            }
                        }
                        for i, post in enumerate(posts)
                    ]
                }
            },
        )

    mock_sources(monkeypatch, handle)
    payload = {
        "source_names": ["r/Showerthoughts"],
        "include_keywords": ["未出现", "shower"],
        "exclude_keywords": ["blocked"],
    }
    data = radar.post("/api/radar/fetch", json=payload).json()
    assert data["added"] == 2
    [source] = data["sources"]
    assert source["ok"] and source["count"] == 4 and source["added"] == 2
    assert not source["fallback"]
    [(url, user_agent)] = seen
    assert url.path == "/r/Showerthoughts/top.json" and url.params["t"] == "day"
    assert "/u/example" in user_agent
    query = radar.get("/api/radar", params={"platform": "reddit", "status": "new"}).json()
    assert query["counts"]["all"] == query["counts"]["reddit"] == query["total"] == 2
    second, first = query["items"]
    assert first["content"] == body.strip() and len(first["summary"]) <= 800
    assert first["url"] == "https://www.reddit.com/r/test/comments/0/"
    assert first["heat"] == "301" and second["heat"] == "0"
    assert int(datetime.fromisoformat(first["published_at"]).timestamp()) == stamp
    assert source in query["sources"]
    assert radar.post("/api/radar/fetch", json=payload).json()["added"] == 0


def test_rss_fallback_and_per_source_errors(radar, monkeypatch):
    stamp = datetime.now(TZ).isoformat(timespec="seconds")
    seen = []

    def handle(request):
        seen.append(request.url.path)
        if request.url.path.endswith(".json"):
            return httpx.Response(429)
        if request.url.path == "/r/AskReddit/top.rss":
            assert request.url.params["limit"] == "10" and request.url.params["t"] == "day"
            return httpx.Response(
                200,
                text=f"""<feed xmlns="http://www.w3.org/2005/Atom">
                <entry><title>Ask me</title><link href="/r/AskReddit/comments/a"/>
                <content type="html">&lt;p&gt;正文&lt;/p&gt;</content>
                <published>{stamp}</published></entry></feed>""",
            )
        if request.url.path == "/zhihu":
            return httpx.Response(
                200,
                json={
                    "data": [{"title": "连接", "url": "https://zhihu.com/question/1", "hot": 100}]
                },
            )
        return httpx.Response(403)

    mock_sources(monkeypatch, handle)
    response = radar.post(
        "/api/radar/fetch", json={"source_names": ["r/AskReddit", "r/todayilearned", "知乎热榜"]}
    ).json()
    assert response["added"] == 2
    assert len(seen) == 5
    reports = {s["name"]: s for s in response["sources"]}
    assert reports["r/AskReddit"]["ok"] and reports["r/AskReddit"]["fallback"]
    failed = reports["r/todayilearned"]
    assert not failed["ok"] and "429" in failed["error"] and "403" in failed["error"]
    query = radar.get("/api/radar", params={"sort": "published_at"}).json()
    assert failed in query["sources"] and failed["last_fetch_at"]
    reddit, zhihu = query["items"]
    assert reddit["content"] == "正文" and reddit["published_at"] == stamp
    assert zhihu["platform"] == "zhihu" and zhihu["published_at"] is None
    assert zhihu["heat"] == "100"


def test_only_fetch_selected_sources_and_preserve_full_rss(radar, monkeypatch):
    Path("config/sources.yaml").write_text(
        """sources:
  - {name: 订阅, kind: rss, platform: wechat, url: https://example.org/feed}
  - {name: 微博, kind: dailyhot, enabled: false, url: https://example.org/hot}
""",
        encoding="utf-8",
    )
    seen = []

    def handle(request):
        seen.append(request.url.path)
        return httpx.Response(
            200,
            text="""<feed xmlns="http://www.w3.org/2005/Atom">
          <entry><title>测试</title><link href="https://mp.weixin.qq.com/s/example"/>
          <summary>摘要</summary><content>原文全部内容</content>
          <updated>2020-01-01T00:00:00Z</updated></entry></feed>""",
        )

    mock_sources(monkeypatch, handle)
    assert radar.post("/api/radar/fetch", json={"source_names": []}).json() == {
        "added": 0,
        "sources": [],
    }
    assert radar.post("/api/radar/fetch", json={"source_names": ["未知"]}).status_code == 422
    assert radar.post("/api/radar/fetch", json={}).json()["added"] == 1
    assert seen == ["/feed"]
    [item] = radar.get("/api/radar").json()["items"]
    assert item["published_at"] is None and item["platform"] == "wechat"
    assert item["summary"] == "摘要" and item["content"] == "原文全部内容"


def test_batch_merge_status_pagination_and_delete(radar):
    base = "/api/radar"
    ingest = base + "/ingest"
    card = {
        "title": "小红书笔记",
        "url": "https://www.xiaohongshu.com/explore/abc?utm_campaign=test",
        "heat": "598赞",
    }
    data = radar.post(ingest, json=card).json()
    [item_id] = data["ids"]
    path = f"{base}/{item_id}"
    assert radar.patch(path, json={"status": "used"}).status_code == 200
    pasted = {
        "platform": "douban",
        "title": "短评",
        "url": "",
        "content": "这是一篇观后感",
        "published_at": "2025-04-05T12:23",
    }
    batch = radar.post(
        ingest,
        json=[
            {
                **card,
                "url": "https://www.xiaohongshu.com/explore/abc",
                "content": "正文",
                "top_comments": ["热评 A"],
            },
            pasted,
            pasted,
            {"title": "消息", "source_name": "V2EX"},
        ],
    ).json()
    assert batch["added"] == 2 and batch["duplicates"] == 2
    with closing(connect(DB)) as db:
        stored = get_radar_item(db, item_id)
    assert stored["platform"] == "xiaohongshu" and stored["status"] == "used"
    assert stored["content"] == "正文" and stored["top_comments"] == ["热评 A"]
    assert radar.get(base, params={"q": "热评 a", "status": "used"}).json()["items"] == [stored]
    query = radar.get(base, params={"platform": "community", "page_size": 1, "page": 2}).json()
    assert query["counts"]["community"] == query["counts"]["all"] == query["total"] == 2
    [original] = query["items"]
    assert original["title"] == "短评" and not original["url"]
    assert original["published_at"] == "2025-04-05T12:23:00+08:00"
    assert radar.patch(path, json={"status": "ignored"}).status_code == 200
    assert radar.get(base, params={"status": "ignored"}).json()["total"] == 1
    assert radar.patch(path, json={"status": "fake"}).status_code == 422
    assert radar.delete(path).status_code == 200
    assert radar.delete(path).status_code == 404
    assert radar.patch(path, json={"status": "new"}).status_code == 404
    assert radar.post(ingest, json={"title": "x", "url": "javascript:test()"}).status_code == 422


@pytest.mark.parametrize("scheme", ["chrome", "edge"])
def test_clip_extension_cors(radar, scheme):
    origin = f"{scheme}-extension://" + "a" * 32
    headers = {
        "Origin": origin,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    }
    response = radar.options("/api/radar/ingest", headers=headers)
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == origin
    assert radar.options("/api/run", headers=headers).status_code == 400
