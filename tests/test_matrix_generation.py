"""雷达唯一来源、跨平台写作约束与历史稿件兼容。所有生成均离线。"""

from unittest.mock import patch

import pytest
import yaml
from pydantic import ValidationError

from pipeline import matrix
from pipeline.benchmarks import load_benchmarks
from pipeline.cli import DEFAULTS
from pipeline.generation import generate_draft, mock_draft, polish_draft
from pipeline.ideas import Idea
from pipeline.models import Direction, Draft, GeneratedDraft
from pipeline.storage import News

NEWS = [News(title="不应重复传给模型的新闻副本", source="示例", url="https://example.org/test")]
CONFIG = Direction.model_validate(yaml.safe_load((DEFAULTS / "direction.yaml").read_text("utf-8")))
REDDIT = {
    "title": "Why does my boss send emails after work?",
    "platform": "reddit",
    "source_name": "r/AskReddit",
    "content": "Some details. " * 250 + "My manager expects me to respond at dinner.",
    "top_comments": ["Would it help to schedule emails for tomorrow?"],
}


def test_legacy_and_explicit_target_without_radar():
    old = mock_draft("hot", "", NEWS, None).model_dump(exclude_none=True)
    assert Draft.model_validate(old).extra_platforms is None
    assert "extra_platforms" not in GeneratedDraft.model_json_schema()["properties"]
    douyin_draft = mock_draft("hot", "", NEWS, None, target_platform="douyin")
    assert douyin_draft.extra_platforms and douyin_draft.extra_platforms.douyin
    assert douyin_draft.extra_platforms.zhihu is None
    assert douyin_draft.extra_platforms.toutiao is None
    assert douyin_draft.brief == Draft.model_validate(old).brief
    single_payload = {
        "brief": douyin_draft.brief.model_dump(),
        "douyin": douyin_draft.extra_platforms.douyin.model_dump(),
        "cards": [c.model_dump() for c in douyin_draft.cards],
    }
    with patch("pipeline.generation.request_json", return_value=single_payload) as call:
        out = generate_draft(CONFIG, "2026-12-12", "hot", "", NEWS, None, target_platform="douyin")
    assert out.extra_platforms and out.extra_platforms.douyin and out.extra_platforms.zhihu is None
    assert "douyin" in call.call_args.args[2]["required"]
    assert "zhihu" not in call.call_args.args[2]["properties"]
    assert call.call_args.args[1]["新闻"][0]["title"] == NEWS[0].title


@pytest.mark.parametrize(("mode", "target"), [("hot", "zhihu"), ("spark", "xhs_spark")])
def test_radar_unique_material_and_polish(mode, target):
    mock = mock_draft(mode, REDDIT["title"], NEWS, None, radar=REDDIT, target_platform=target)
    assert "工作群" in mock.brief.topic and REDDIT["title"] not in mock.model_dump_json()
    if target == "zhihu":
        assert mock.extra_platforms and mock.extra_platforms.zhihu
        assert mock.extra_platforms.douyin is None and mock.extra_platforms.toutiao is None
    else:
        assert mock.extra_platforms is None
    examples = load_benchmarks(DEFAULTS / "benchmarks.yaml")

    def refine(instruction, payload, schema):
        assert "本土化" in instruction and payload["目标平台"] == target
        revised = payload["初稿"]
        if target == "zhihu":
            assert "zhihu" in schema["required"] and "douyin" not in schema["properties"]
            revised["zhihu"]["question"] = "下班后工作群收到「在吗」，到底要不要秒回？"
        else:
            assert "quote" in schema["required"] and "extra_platforms" not in schema["properties"]
            revised["body"] = "刚端起饭碗，工作群弹出一句在吗，这顿饭瞬间就不香了。"
        return revised

    with patch("pipeline.generation.request_json", side_effect=refine) as call:
        polished = polish_draft(mock, CONFIG, radar=REDDIT, target_platform=target)
    if target == "zhihu":
        assert polished.extra_platforms and polished.extra_platforms.zhihu
        assert polished.extra_platforms.zhihu.question.startswith("下班后工作群")
    else:
        assert polished.xhs.body.startswith("刚端起饭碗")
    assert polished.brief == mock.brief
    response = call.call_args.args[1]["初稿"]
    with (
        patch("pipeline.generation.load_benchmarks", return_value=examples),
        patch("pipeline.generation.request_json", return_value=response) as call,
    ):
        actual = generate_draft(
            CONFIG,
            "2026-12-12",
            mode,
            REDDIT["title"],
            NEWS,
            None,
            radar=REDDIT,
            target_platform=target,
        )
    assert actual.extra_platforms == polished.extra_platforms
    instruction, payload, schema = call.call_args.args
    assert "本土化" in instruction and "不得照抄" in instruction
    assert payload["目标平台"] == target
    if target == "zhihu":
        assert "zhihu" in schema["required"] and "douyin" not in schema["properties"]
    else:
        assert "quote" in schema["required"] and "extra_platforms" not in schema["properties"]
    assert len(payload["新闻"]) == 1 and payload["新闻"][0]["id"] == 1
    assert payload["新闻"][0]["title"] == REDDIT["title"]
    assert payload["新闻"][0]["platform"] == "reddit"
    assert len(payload["新闻"][0]["content"]) <= 600 and not payload["人工选题"]
    assert payload["对标爆款范例"] and "语料" not in payload
    broken = dict(response)
    broken.pop("zhihu" if target == "zhihu" else "quote")
    with patch("pipeline.generation.request_json", return_value=broken):
        assert polish_draft(actual, CONFIG, radar=REDDIT, target_platform=target) is actual


@pytest.mark.parametrize(
    "platform,field,bad",
    [
        ("douyin", "caption", "字" * 61),
        ("douyin", "hashtags", ["#一", "#一", "#二"]),
        ("douyin", "hashtags", ["#一", "#二"]),
        ("douyin", "pinned_comments", ["一", "二", "三"]),
        ("zhihu", "question", "字" * 51),
        ("toutiao", "body", "字" * 149),
        ("toutiao", "body", "字" * 401),
        ("toutiao", "image_indices", [1, 1]),
        ("toutiao", "image_indices", [1, 6]),
    ],
)
def test_matrix_validation(platform, field, bad):
    data = mock_draft("hot", "", NEWS, None, radar=REDDIT).model_dump()
    data["extra_platforms"][platform][field] = bad
    with pytest.raises(ValidationError):
        Draft.model_validate(data)


def test_extra_cards_allowed_only_for_legacy():
    data = mock_draft("hot", "", NEWS, None, radar=REDDIT).model_dump()
    data["cards"][1:1] = [data["cards"][1]] * 3
    Draft.model_validate(data)
    with pytest.raises(ValidationError):
        matrix.MatrixDraft.model_validate(data)


def test_long_idea_fits_matrix_cards_without_losing_text():
    idea = Idea(
        id=1,
        kind="story",
        title="风中故事",
        summary=("猫" * 49 + "。") * 6,
        question="接下来呢？",
        style="editorial",
    )
    assert len(mock_draft("idea", "", [], None, idea).cards) == 8
    draft = mock_draft("idea", "", [], None, idea, target_platform="xhs_cards")
    assert len(draft.cards) == 7
    assert "".join(card.body for card in draft.cards[1:-1]) == idea.summary


def test_radar_sources_and_original_writing():
    data = mock_draft("hot", "", NEWS, None, radar=REDDIT).model_dump()
    answer = data["extra_platforms"]["zhihu"]
    with patch("pipeline.generation.request_json", return_value=data):
        data["brief"]["news_ids"] = [2]
        with pytest.raises(ValueError, match="唯一素材"):
            generate_draft(CONFIG, "2026-12-12", "hot", "", NEWS, None, radar=REDDIT)
        data["brief"]["news_ids"] = [1]
        answer["answer"] = REDDIT["top_comments"][0] + "\n" + answer["answer"]
        with pytest.raises(ValueError, match="英文原句"):
            generate_draft(CONFIG, "2026-12-12", "hot", "", NEWS, None, radar=REDDIT)
        answer["answer"] = "简单一段也算回答吗？"
        with pytest.raises(ValueError, match="3~4 点"):
            generate_draft(CONFIG, "2026-12-12", "hot", "", NEWS, None, radar=REDDIT)
