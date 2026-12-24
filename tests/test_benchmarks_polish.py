from pathlib import Path
from unittest.mock import patch

import httpx
import yaml
from fastapi.testclient import TestClient

from pipeline.benchmarks import load_benchmarks
from pipeline.collectors import _dailyhot
from pipeline.generation import mock_draft, polish_draft
from pipeline.models import Direction
from pipeline.web.app import app


def test_benchmarks_pick_and_missing(tmp_path: Path):
    assert load_benchmarks(tmp_path / "missing.yaml").items == []
    bm = load_benchmarks(Path("src/pipeline/defaults/benchmarks.yaml"))
    spark_examples = bm.pick("spark", limit=2)
    assert len(spark_examples) == 2
    assert "爆点拆解" in spark_examples[0]
    assert "大字句" in spark_examples[0]


def test_polish_draft_updates_and_falls_back():
    config = Direction.model_validate(
        yaml.safe_load(Path("src/pipeline/defaults/direction.yaml").read_text(encoding="utf-8"))
    )
    draft = mock_draft("spark", "", [], None, spark_index=0)
    polished_payload = {
        "brief": draft.brief.model_dump(),
        "quote": "原来==放假前一晚==真的最爽",
        "titles": ["原来放假前一晚真的最爽", "你最爽的是哪一刻？", "关掉闹钟的那个晚上"],
        "body": "明早不用早起，今晚连刷牙都想慢点。结果真到放假那天，起床就开始心疼时间了。",
        "first_comments": ["把五个闹钟挨个关掉那一下最解压。", "有人更喜欢放假第一天早上吗？"],
        "hashtags": ["#放假前一晚", "#生活日常"],
        "sections": [s.model_dump() for s in draft.article.sections],
        "question": draft.article.question,
    }
    with patch("pipeline.generation.request_json", return_value=polished_payload):
        out = polish_draft(draft, config)
    assert out.cards[0].body == "原来==放假前一晚==真的最爽"
    assert out.brief == draft.brief

    # 若模型擅自改动 brief，必须安全回退初稿
    tampered = {**polished_payload, "brief": {**draft.brief.model_dump(), "topic": "改题"}}
    with patch("pipeline.generation.request_json", return_value=tampered):
        assert polish_draft(draft, config) == draft

    # 若接口抛错，也必须安全回退初稿
    with patch("pipeline.generation.request_json", side_effect=ValueError("bad json")):
        assert polish_draft(draft, config) == draft


def test_dailyhot_v2ex_content_and_created():
    resp = httpx.Response(
        200,
        json=[
            {
                "title": "下班后怎么恢复精力",
                "url": "https://www.v2ex.com/t/123456",
                "content": "每天下班只想躺着刷手机",
                "created": 1797000000,
            }
        ],
    )
    rows = list(_dailyhot(resp))
    assert len(rows) == 1
    title, link, summary, published = rows[0]
    assert link == "https://www.v2ex.com/t/123456"
    assert title == "下班后怎么恢复精力"
    assert summary == "每天下班只想躺着刷手机"
    assert published is not None


def test_config_benchmarks_api():
    client = TestClient(app)
    res = client.get("/api/config/benchmarks")
    assert res.status_code == 200
    assert len(res.json()["data"]["items"]) >= 4


def test_parse_output_prunes_harmless_extra_keys():
    from pipeline.generation import _parse_output
    from pipeline.matrix import MatrixSpark

    draft = mock_draft(
        "spark",
        "",
        [],
        None,
        radar={"title": "测试热点", "platform": "weibo", "content": "测试内容"},
        target_platform="auto",
    )
    raw = {
        "brief": draft.brief.model_dump(),
        "quote": draft.cards[0].body,
        "titles": draft.xhs.titles,
        "body": draft.xhs.body,
        "first_comments": draft.xhs.first_comments,
        "hashtags": draft.xhs.hashtags,
        "sections": [s.model_dump() for s in draft.article.sections],
        "question": draft.article.question,
        "extra_platforms": draft.extra_platforms.model_dump(),
    }
    raw["extra_platforms"]["zhihu"]["image_indices"] = [1]
    parsed = _parse_output(MatrixSpark, raw, "生活微共鸣", {"title": "测试热点", "platform": "weibo"})
    assert parsed.extra_platforms is not None
    assert parsed.extra_platforms.zhihu.question == draft.extra_platforms.zhihu.question
