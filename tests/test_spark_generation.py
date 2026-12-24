from typing import get_args
from unittest.mock import patch

import pytest
import yaml
from pydantic import ValidationError

from pipeline.cli import DEFAULTS
from pipeline.generation import generate_draft, mock_draft, structure_reference
from pipeline.ideas import Idea
from pipeline.models import Direction, Draft, SparkCard, SparkColor, parse_highlight
from pipeline.storage import News, VaultItem

CONFIG = Direction.model_validate(yaml.safe_load((DEFAULTS / "direction.yaml").read_text("utf-8")))


def test_spark_examples_and_archives():
    for index, formula in enumerate(("生活微共鸣", "脑洞搞笑提问", "集体怀旧", "日常轻争议")):
        draft = mock_draft("spark", "", [], None, spark_index=index)
        assert draft.brief.mode == "spark"
        assert len(draft.cards) == 1
        card = draft.cards[0]
        assert isinstance(card, SparkCard) and card.color in get_args(SparkColor)
        assert "".join(parse_highlight(card.body)) == draft.xhs.titles[0] == card.title
        assert 20 <= len(draft.xhs.body) <= 80
        assert len(draft.xhs.first_comments) == len(draft.article.sections) == 2
        assert draft.xhs.title_formulas[0] == formula
        assert not draft.image_prompts
        assert Draft.model_validate_json(draft.model_dump_json()) == draft
        structure = structure_reference(draft)
        assert formula in structure and "一处高亮" in structure and card.title not in structure


def test_spark_topic_and_sources():
    idea = Idea(
        id=8,
        kind="story",
        title="橡皮",
        summary="课桌上突然多了块橡皮。",
        question="谁在借东西？",
        style="cinema",
    )
    draft = mock_draft("spark", "同桌的橡皮", [], None, idea, spark_index=2)
    assert "同桌的橡皮" in draft.cards[0].body
    assert "虚构故事" in draft.xhs.body
    assert draft.article.question == idea.question
    news = News(title="开学日", url="https://example.org/school", source="示例")
    assert mock_draft("spark", "", [news], None).brief.news_ids == [1]
    vault = VaultItem(
        id=9,
        category="nostalgia",
        title="课间十分钟",
        content="下课铃响了。",
        used_count=0,
        last_used_at=None,
        created_at="2026-12-12",
    )
    sample = mock_draft("spark", "", [], vault)
    assert sample.brief.vault_ids == [9]
    assert vault.title in sample.cards[0].body


@pytest.fixture
def response():
    return {
        "brief": {
            "mode": "spark",
            "topic": "课间",
            "angle": "童年",
            "news_ids": [],
            "vault_ids": [],
        },
        "quote": "小时候有人陪你==跳皮筋==吗？",
        "titles": ["小时候有人陪你跳皮筋吗？", "还会跳皮筋吗？", "课间的操场"],
        "body": "刚听到那句小皮球，脚就想跟着跳了。你们那边下一句唱什么？",
        "first_comments": ["香蕉梨，我先接上了。", "有没有人拿两把椅子在家练过？"],
        "hashtags": ["#课间十分钟"],
        "sections": [
            {"heading": "放学", "body": "操场上总有这么几个身影。"},
            {"heading": "回家", "body": "两张凳子也能撑起一根皮筋。"},
        ],
        "question": "你们那边还有什么版本？",
    }


def test_spark_prompt_and_sources(response):
    args = CONFIG, "2026-12-12", "spark", "课间", [], None
    with patch("pipeline.generation.request_json", return_value=response) as request:
        draft = generate_draft(*args, spark_index=2, structure="三段")
        instruction, payload, schema = request.call_args.args
        assert "共鸣大字报" in instruction and "1200" not in instruction
        assert "集体怀旧" in payload["切入公式"] and payload["结构参考"] == "三段"
        assert "quote" in schema["required"] and "cards" not in schema["properties"]
        assert draft.cards[0].body == response["quote"]
        assert draft.xhs.titles[0] == response["quote"].replace("==", "")
        response["brief"]["vault_ids"] = [8]
        with pytest.raises(ValueError, match="未提供"):
            generate_draft(*args)
        response["brief"]["vault_ids"] = []
        response["brief"]["news_ids"] = [1]
        with pytest.raises(ValueError, match="未提供"):
            generate_draft(*args)


def test_long_quote_keeps_keyword_in_short_title(response):
    response["quote"] = "小时候课间有没有人陪你在操场的角落==跳皮筋==呀？"
    assert len(response["quote"]) - 4 == 22
    args = CONFIG, "2026-12-12", "spark", "课间", [], None
    with patch("pipeline.generation.request_json", return_value=response):
        assert generate_draft(*args).cards[0].title == response["titles"][0]
        response["titles"][0] = "完全换个话题"
        with pytest.raises(ValueError, match="保留高亮词"):
            generate_draft(*args)


@pytest.mark.parametrize(
    "field, value",
    [
        ("quote", "小时候有人陪你跳皮筋吗？"),
        ("quote", "==小时候==有人陪你==跳皮筋==吗？"),
        ("quote", "小时候==皮筋==" + "呀" * 18),
        ("titles", ["字" * 21, "课间", "放学"]),
        ("body", "字" * 19),
        ("body", "字" * 81),
        ("body", "这是什么呢？要去哪里呢？有没有人呢？都在忙什么呢？"),
        ("body", "1. 今天聊一聊小时候的游戏。\n2. 明天再说说操场。"),
        ("body", "总之，放学之后我们一起去操场看看大家都在做什么吧。"),
        ("first_comments", ["第一条", "第二条", "第三条"]),
        ("cards", []),
    ],
)
def test_spark_invalid_response(response, field, value):
    response[field] = value
    with (
        patch("pipeline.generation.request_json", return_value=response),
        pytest.raises(ValidationError),
    ):
        generate_draft(CONFIG, "2026-12-12", "spark", "课间", [], None)


@pytest.mark.parametrize(
    "quote",
    [
        "领的时候挺积极，==免费==的照样过期",
        "==这个==怎么又过期了？",
        "我领的==优惠券==结果却…",
        "我领的优惠券==竟然==过期了",
    ],
)
def test_reject_ambiguous_or_truncated_model_quotes(response, quote):
    response["quote"] = quote
    with (
        patch("pipeline.generation.request_json", return_value=response),
        pytest.raises(ValueError, match="主体|高亮|截断"),
    ):
        generate_draft(CONFIG, "2026-12-12", "spark", "课间", [], None)
