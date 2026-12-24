import json
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from pipeline import cli, generation
from pipeline.benchmarks import learned_style
from pipeline.models import Direction
from pipeline.storage import News
from pipeline.web.app import app

SAMPLES = "/api/skills/samples"
UPLOAD = SAMPLES + "/import"
BOOKS = "/api/skills/playbooks"
LEARN = "/api/skills/learn"
RULES = {
    "title_patterns": [{"formula": f"公式{i}", "example": f"示例{i}"} for i in range(5)],
    "content_rules": {
        "opening": "从具体场景开头",
        "rhythm": "短句",
        "spacing": "保留段间距",
        "length": "短文",
        "taboos": "不说教",
    },
    "preferred_keywords": ["职场", "加班"],
    "avoid_keywords": ["汽车"],
    "summary_prompt": "先给出工作场景，再写人的选择。",
}


@pytest.fixture
def studio(monkeypatch):
    with TemporaryDirectory(dir=Path.cwd()) as temp, monkeypatch.context() as scope:
        scope.chdir(temp)
        scope.setenv("LLM_API_KEY", "")
        with TestClient(app) as client:
            yield client


def test_import_dedup_and_enrich(studio):
    note = {
        "platform": "xhs",
        "title": "加班后你还有力气做饭吗",
        "note_url": "https://example.org/post/1?utm_source=feed",
        "liked_count": "1.2万+",
    }
    result = studio.post(
        UPLOAD,
        json=[
            note,
            {**note, "note_url": "https://example.org/post/2"},
            {
                **note,
                "note_url": "https://example.org/post/1",
                "title": "已改名",
                "desc": "下班后只想休息。",
                "comment_count": "1,025",
                "tag_list": "#打工人 #晚饭",
            },
            {"platform": "wechat", "title": note["title"]},
            {"platform": "wechat", "title": "另一个无链接样本"},
        ],
    )
    assert result.json() == {"added": 3, "updated": 1, "duplicates": 1}
    assert studio.post(UPLOAD, json=[note]).json()["duplicates"] == 1
    found = studio.get(SAMPLES, params={"q": "晚饭"}).json()
    assert found["counts"] == {"xiaohongshu": 1, "douyin": 0, "wechat": 2, "zhihu": 0}
    [item] = found["items"]
    assert item["title"] == note["title"] and item["body"] == "下班后只想休息。"
    assert item["likes"] == 12000 and item["comments_count"] == 1025
    assert item["tags"] == ["打工人", "晚饭"]
    assert item["source_url"] == note["note_url"]
    assert (
        studio.post(
            UPLOAD,
            json=[
                {"platform": "zhihu", "title": "正文A"},
                {"platform": "zhihu", "title": "正文B", "url": "javascript:bad"},
            ],
        ).status_code
        == 422
    )
    assert studio.get(SAMPLES).json()["total"] == 3


def test_file_import_search_edit_delete(studio):
    csv = "标题,正文,点赞,评论数,标签\n问题一,答案,10,1,生活\n问题二,回复,25,5,生活\n"
    response = studio.post(
        UPLOAD, params={"platform": "zhihu"}, files={"file": ("样本.csv", csv.encode("utf-8-sig"))}
    )
    assert response.json()["added"] == 2
    video = [
        {
            "desc": "下班后的十分钟",
            "digg_count": "4.5k",
            "aweme_url": "https://www.douyin.com/video/1",
        }
    ]
    uploaded = studio.post(UPLOAD, files={"file": ("samples.json", json.dumps(video))})
    assert uploaded.json()["added"] == 1
    page = studio.get(SAMPLES, params={"page_size": 1, "page": 2, "platform": "zhihu"}).json()
    assert page["total"] == 2
    [item] = page["items"]
    assert item["title"] == "问题一" and item["likes"] == 10
    first = studio.get(SAMPLES).json()["items"][0]
    assert first["platform"] == "douyin" and first["likes"] == 4500
    url = f"{SAMPLES}/{item['id']}"
    assert studio.put(url, json={"platform": "zhihu", "title": "问题二"}).status_code == 409
    assert studio.put(url, json={"platform": "zhihu", "title": "新标题", "likes": 999}).is_success
    assert studio.get(SAMPLES, params={"q": "新标题"}).json()["total"] == 1
    assert studio.delete(url).is_success
    assert studio.delete(url).status_code == 404


def test_learn_limit_order_and_manual_update(studio, monkeypatch):
    assert studio.get(BOOKS).json()["playbooks"] == dict.fromkeys(
        ("douyin", "xiaohongshu", "wechat", "zhihu")
    )
    calls = []

    def fake(instruction, payload, schema):
        calls.append(payload)
        assert schema["properties"]["summary_prompt"]["maxLength"] == 400
        return RULES

    monkeypatch.setattr(generation, "request_json", fake)
    options = {"platform": "wechat", "limit": 5}
    items = [
        {"title": str(i), "body": "正文" * 400, "platform": "wechat", "likes": i // 2}
        for i in range(7)
    ]
    assert studio.post(UPLOAD, json=items[:4]).is_success
    assert studio.post(LEARN, json=options).status_code == 422
    assert not calls
    assert studio.post(
        UPLOAD, json=[*items[4:], {"platform": "douyin", "title": "抖音", "likes": 10000}]
    ).is_success
    learned = studio.post(LEARN, json=options).json()
    assert [row["title"] for row in calls[0]["samples"]] == ["6", "5", "4", "3", "2"]
    assert all(len(row["body"]) == 500 and "source_url" not in row for row in calls[0]["samples"])
    assert learned["sample_count"] == 5 and learned["learned_at"] == learned["updated_at"]
    assert learned["summary_prompt"] == RULES["summary_prompt"]
    assert studio.get(BOOKS).json()["playbooks"]["wechat"] == learned
    changed = studio.put(BOOKS + "/wechat", json={**RULES, "preferred_keywords": ["回忆"]}).json()
    assert changed["learned_at"] == learned["learned_at"] and changed["sample_count"] == 5
    assert changed["preferred_keywords"] == ["回忆"]
    monkeypatch.setattr(
        generation, "request_json", lambda *args: {**RULES, "summary_prompt": "太长" * 201}
    )
    assert studio.post(LEARN, json=options).status_code == 422
    assert studio.get(BOOKS).json()["playbooks"]["wechat"] == changed
    manual = studio.put(BOOKS + "/douyin", json=RULES).json()
    assert manual["learned_at"] is None and manual["sample_count"] == 0


def test_import_only_extension_post(studio):
    headers = {"Origin": "chrome-extension://" + "a" * 32, "Access-Control-Request-Method": "POST"}
    assert studio.options(UPLOAD, headers=headers).is_success
    assert studio.options(LEARN, headers=headers).status_code == 400


def test_learned_generation_uses_similar_platform_samples(studio, monkeypatch):
    notes = [
        {"title": "加班太晚吃什么", "likes": 130, "body": "夜宵" * 300},
        {"title": "末班地铁", "tags": ["加班"], "likes": 300},
        {"title": "晚饭", "body": "加班晚归", "likes": 50},
        {"title": "团购", "likes": 50000},
        {"title": "加班费", "likes": 5},
        {"title": "加班专栏", "likes": 60000, "platform": "wechat"},
    ]
    assert studio.post(UPLOAD + "?platform=xiaohongshu", json=notes).json()["added"] == 6
    assert learned_style("xhs_spark", "加班") == ("", {})
    monkeypatch.setattr(generation, "request_json", lambda *args: RULES)
    assert studio.post(LEARN, json={"platform": "xiaohongshu"}).is_success
    for target in ("auto", "xhs_spark", "xhs_cards"):
        assert RULES["summary_prompt"] in learned_style(target)[0]
    for target in ("douyin", "wechat", "zhihu", "toutiao"):
        assert learned_style(target, "加班") == ("", {})

    config = Direction.model_validate(
        yaml.safe_load((cli.DEFAULTS / "direction.yaml").read_text("utf-8"))
    )
    news = [News(title="加班", source="示例", url="https://example.org/")]
    draft = generation.mock_draft("hot", "加班", news, None, target_platform="xhs_cards")

    def check_prompt(instruction, payload, schema):
        assert RULES["summary_prompt"] in instruction and "明确写出主语" in instruction
        if "初稿" not in payload:
            examples = payload["对标爆款范例"]
            assert [example["标题"] for example in examples] == [
                "末班地铁",
                "加班太晚吃什么",
                "晚饭",
            ]
            assert examples[1]["正文节选"] == "夜宵" * 120
            assert payload["标题公式参考"] == RULES["title_patterns"]
        return draft.model_dump()

    monkeypatch.setattr(generation, "request_json", check_prompt)
    result = generation.generate_draft(
        config, "2026-12-13", "hot", "加班", news, None, target_platform="xhs_cards"
    )
    assert result.model_dump() == draft.model_dump()
    assert generation.polish_draft(result, config, target_platform="xhs_cards") == result


def test_spark_radar_keeps_the_source_separate_from_learned_examples(studio, monkeypatch):
    config = Direction.model_validate(
        yaml.safe_load((cli.DEFAULTS / "direction.yaml").read_text("utf-8"))
    )
    radar = {"title": "下班后的工作群", "platform": "weibo", "content": "加班需要提前说吗？"}
    samples = [{"title": f"职场加班问答{i}", "body": "约定下班时间"} for i in range(5)]
    studio.post(UPLOAD + "?platform=xiaohongshu", json=samples).raise_for_status()
    studio.put(BOOKS + "/xiaohongshu", json=RULES).raise_for_status()
    draft = generation.mock_draft("spark", "", [], None, radar=radar, target_platform="xhs_spark")

    def answer(instruction, payload, schema):
        assert RULES["summary_prompt"] in instruction and "情绪痛点" in instruction
        assert len(payload["新闻"]) == 1 and payload["新闻"][0]["platform"] == "weibo"
        assert len(payload["对标爆款范例"]) == 3
        assert payload["对标爆款范例"][0]["正文节选"] == "约定下班时间"
        return {
            "quote": "下班后还要回==工作群==吗？",
            "brief": draft.brief.model_dump(),
            "titles": draft.xhs.titles,
            "body": draft.xhs.body,
            "first_comments": draft.xhs.first_comments,
            "hashtags": draft.xhs.hashtags,
            "sections": [s.model_dump() for s in draft.article.sections],
            "question": draft.article.question,
            "extra_platforms": draft.extra_platforms.model_dump(),
        }

    monkeypatch.setattr(generation, "request_json", answer)
    result = generation.generate_draft(
        config, "2026-12-13", "spark", "", [], None, radar=radar, target_platform="xhs_spark"
    )
    assert result.xhs.titles[0] == "下班后还要回工作群吗？"
    assert result.brief.news_ids == [1]


def test_radar_live_scoring_precedes_pagination_and_tracks_edits(studio):
    url = "/api/radar"
    cards = [{"title": "职场", "top_comments": ["加班加班"]}, {"title": "旅行"}, {"title": "汽车"}]
    assert studio.post(url + "/ingest", json=cards).json()["added"] == 3
    assert studio.get(url).json()["items"][0]["title"] == "汽车"
    studio.put(BOOKS + "/wechat", json=RULES).raise_for_status()
    studio.put(
        BOOKS + "/zhihu", json={**RULES, "preferred_keywords": ["职场", "旅行"]}
    ).raise_for_status()
    data = studio.get(url, params={"page_size": 1}).json()
    assert data["has_skills"] and data["total"] == 3
    assert set(data["preferred_keywords"]) == {"职场", "加班", "旅行"}
    assert data["avoid_keywords"] == ["汽车"]
    [top] = data["items"]
    assert top["title"] == "职场" and top["match_score"] == 100 and "加班" in top["match_label"]
    ranked = studio.get(url + "?sort=match_score").json()["items"]
    assert [row["match_score"] for row in ranked] == [100, 75, 25]
    assert studio.get(url + "?sort=collected_at").json()["items"][0]["title"] == "汽车"
    studio.put(
        BOOKS + "/wechat", json={**RULES, "preferred_keywords": [], "avoid_keywords": ["职场"]}
    ).raise_for_status()
    assert studio.get(url).json()["items"][0]["title"] == "旅行"


def test_fetch_and_daily_score_before_source_limit(studio, monkeypatch):
    Path("config").mkdir()
    Path("config/sources.yaml").write_text(
        "limit_per_source: 1\nsources:\n  - {name: 测试榜, kind: dailyhot, url: https://example.org/hot}\n",
        encoding="utf-8",
    )
    studio.put(BOOKS + "/douyin", json=RULES).raise_for_status()
    rows = [
        {"title": "汽车", "url": "https://example.org/1"},
        {"title": "下班", "desc": "职场加班", "url": "https://example.org/2"},
    ]
    client = httpx.Client
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=rows))
    monkeypatch.setattr(httpx, "Client", lambda **kw: client(transport=transport, **kw))
    fetched = studio.post("/api/radar/fetch", json={}).json()
    assert fetched["added"] == 1 and fetched["items"][0]["match_score"] == 100
    assert fetched["items"][0]["title"] == "下班"
    rows[-1].update(title="周末", url="https://example.org/3")
    cli.radar_daily()
    assert {i["title"] for i in studio.get("/api/radar").json()["items"]} == {"下班", "周末"}
