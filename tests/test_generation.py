import json
import os
from base64 import b64encode
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
import pytest
import yaml
from PIL import Image
from pydantic import ValidationError

from pipeline.cli import DEFAULTS
from pipeline.generation import (
    generate_draft,
    idea_cards,
    illustrate,
    mock_draft,
    structure_reference,
)
from pipeline.ideas import Idea
from pipeline.models import Direction, Draft, GeneratedDraft
from pipeline.storage import News, VaultItem

NEWS = [News(title="旧唱片", source="示例", url="https://example.org/test")]
CONFIG = Direction.model_validate(yaml.safe_load((DEFAULTS / "direction.yaml").read_text("utf-8")))


@pytest.mark.parametrize(
    "field, key, value",
    [
        ("brief", "mode", "hybrid"),
        ("brief", "news_ids", ["1"]),
        ("brief", "news_ids", [0]),
        ("brief", "news_ids", [1, 1]),
        ("brief", "injected", "多余字段"),
        ("xhs", "titles", ["标题一", "标题二"]),
        ("xhs", "titles", ["重复", "重复", "第三"]),
        ("xhs", "titles", list("一二三四五六")),
        ("xhs", "title_formulas", ["开放提问", "细节观察"]),
        ("xhs", "first_comments", ["仅一条"]),
        ("xhs", "first_comments", ["问", "问"]),
        ("xhs", "first_comments", list("一二三四")),
        ("xhs", "short_post", "字" * 79),
        ("xhs", "short_post", "字" * 151),
        ("xhs", "hashtags", ["#主题", "#话题", "标签"]),
        ("article", "sections", []),
        ("article", "lead", "  "),
        ("card", "body", "超" * 61),
        ("card", "title", "一行\n二行"),
        ("card", "kind", "ending"),
    ],
)
def test_strict_draft(field, key, value):
    obj = mock_draft("hot", "旧唱片", NEWS, None).model_dump()
    section = obj["cards"][0] if field == "card" else obj[field]
    section[key] = value
    with pytest.raises(ValidationError):
        Draft.model_validate_json(json.dumps(obj))


def test_card_count_and_prompts():
    obj = mock_draft("hot", "", NEWS, None).model_dump()
    with pytest.raises(ValidationError):
        Draft.model_validate({**obj, "cards": obj["cards"][:4]})
    with pytest.raises(ValidationError):
        Draft.model_validate({**obj, "image_prompts": ["中文配图示例"]})


def test_openai_contract_and_references():
    data = mock_draft("hot", "旧唱片", NEWS, None).model_dump()
    calls = []

    def respond(client, request, **kwargs):
        assert str(request.url) == "https://example.org/v1/chat/completions"
        calls.append(json.loads(request.content))
        return httpx.Response(
            200,
            request=request,
            json={
                "id": "test",
                "model": "local-model",
                "object": "chat.completion",
                "created": 1,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": json.dumps(data)},
                    }
                ],
            },
        )

    env = {
        "LLM_BASE_URL": "https://example.org/v1",
        "LLM_MODEL": "local-model",
        "LLM_API_KEY": "test",
    }
    args = (CONFIG, "2026-12-12", "hot", "旧唱片", NEWS, None)
    with patch.dict(os.environ, env, clear=True), patch.object(httpx.Client, "send", respond):
        assert generate_draft(*args).model_dump() == data
        assert len(calls) == 1 and calls[0]["response_format"] == {"type": "json_object"}
        assert json.loads(calls[0]["messages"][1]["content"])["新闻"][0]["id"] == 1
        os.environ["LLM_JSON_MODE"] = "off"
        data["brief"]["news_ids"] = [2]
        with pytest.raises(ValueError, match="未提供"):
            generate_draft(*args)
        assert "response_format" not in calls[-1]
        data["brief"]["topic"] = "自行更换主题"
        with pytest.raises(ValueError, match="更改"):
            generate_draft(*args)
        data = {"error": "缺少相关素材"}
        with pytest.raises(ValueError, match="缺少相关素材"):
            generate_draft(*args)


def test_optional_image_hook():
    buffer = BytesIO()
    Image.new("RGB", (30, 30), "blue").save(buffer, "PNG")

    def respond(client, request, **kwargs):
        assert str(request.url) == "https://example.org/v1/images/generations"
        assert json.loads(request.content)["prompt"] == "A blue sky."
        return httpx.Response(
            200,
            request=request,
            json={"created": 1, "data": [{"b64_json": b64encode(buffer.getvalue()).decode()}]},
        )

    env = {
        "IMAGE_MODEL": "sample",
        "IMAGE_API_KEY": "token",
        "IMAGE_BASE_URL": "https://example.org/v1",
    }
    with (
        TemporaryDirectory(dir=Path.cwd()) as tmp,
        patch.dict(os.environ, env, clear=True),
        patch.object(httpx.Client, "send", respond),
    ):
        illustrate(["A blue sky."], Path(tmp))
        assert (Path(tmp) / "01.png").read_bytes() == buffer.getvalue()


def test_archive_compatibility_and_strict_generation():
    legacy = Draft.model_validate_json((DEFAULTS / "nostalgia.json").read_bytes())
    assert legacy.xhs.title_formulas == legacy.xhs.first_comments == []
    assert legacy.xhs.short_post == ""
    assert Draft.model_validate_json(legacy.model_dump_json()) == legacy
    assert "开放提问" in structure_reference(legacy)
    with (
        patch("pipeline.generation.request_json", return_value=legacy.model_dump()),
        pytest.raises(ValidationError),
    ):
        generate_draft(CONFIG, "2026-12-12", "nostalgia", "", [], None)
    data = mock_draft("hot", "雨", NEWS, None).model_dump()
    for field in ("title_formulas", "first_comments", "short_post"):
        missing = {k: v for k, v in data["xhs"].items() if k != field}
        with pytest.raises(ValidationError):
            GeneratedDraft.model_validate({**data, "xhs": missing})


def test_mock_variants_on_all_paths_and_shared_cards():
    vault = VaultItem(
        id=1,
        title="铅笔",
        category="nostalgia",
        content="磁带",
        used_count=0,
        last_used_at=None,
        created_at="2026-12-12",
    )
    drafts = [
        mock_draft("hot", "雨", NEWS, None),
        mock_draft("hybrid", "雨" * 100, NEWS, vault),
        mock_draft("nostalgia", "", [], vault),
        mock_draft("nostalgia", "雨", [], vault),
    ]
    for n in (1, 40):
        idea = Idea(
            id=1,
            kind="story",
            title="雨" * n,
            summary="云" * min(300, 8 * n),
            question="？" * min(60, 2 * n),
            style="cinema",
        )
        result = mock_draft("idea", "", [], None, idea)
        assert result.cards == idea_cards(idea, idea.title)
        assert "虚构故事" in result.xhs.short_post
        drafts.append(result)
    for draft in drafts:
        assert len(draft.xhs.titles) == len(draft.xhs.title_formulas)
        assert 2 <= len(draft.xhs.first_comments) <= 3
        assert 80 <= len(draft.xhs.short_post) <= 150


def test_structure_reuses_rhythm_without_old_material():
    old = mock_draft("hot", "旧唱片", NEWS, None)
    old.xhs.title_formulas[-1] = "旧唱片的来历"
    reference = structure_reference(old)
    assert "情绪共鸣" in reference and "小红书共3段" in reference
    assert "长文导语" in reference and "卡片共5张" in reference
    assert "旧唱片" not in reference and old.cards[0].body not in reference
    news = [News(title="海上日出", source="日报", url="https://example.org/sun")]
    sample = mock_draft("hot", "日出", news, None, structure=reference)
    with patch("pipeline.generation.request_json", return_value=sample.model_dump()) as request:
        generate_draft(CONFIG, "2026-12-12", "hot", "日出", news, None, structure=reference)
    _, payload, schema = request.call_args.args
    assert payload["结构参考"] == reference and payload["人工选题"] == "日出"
    assert "旧唱片" not in json.dumps(payload, ensure_ascii=False)
    required = schema["$defs"]["GeneratedXhs"]["required"]
    assert {"title_formulas", "first_comments", "short_post"} <= set(required)
