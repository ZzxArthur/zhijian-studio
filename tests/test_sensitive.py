from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from pipeline.cli import DEFAULTS
from pipeline.sensitive import SensitiveWords
from pipeline.web.config import router

URL = "/api/config/sensitive_words"
PATH = Path("config/sensitive_words.yaml")


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(router)
    with TemporaryDirectory(dir=Path.cwd()) as tmp, monkeypatch.context() as scope:
        scope.chdir(tmp)
        PATH.parent.mkdir()
        copyfile(DEFAULTS / PATH.name, PATH)
        with TestClient(app) as browser:
            yield browser


def test_all_review_fields_and_unicode_offsets(client):
    fields = {
        "标题 1": "🥇全网第一！",
        "笔记正文": "  私信我，私信我  ",
        "话题标签": "#零风险 #摄影",
        "首评": "加微信",
        "卡片 1 · 标题": "全网最低价",
        "卡片 2 · 正文": "扫码进群",
        "长文正文": "## 观察\n不轻信**包治百病**，警惕稳赚不赔。\n",
        "标题 2": "慢慢走过这条长街",
    }
    result = client.post(URL + "/scan", json={"fields": fields}).json()
    assert [h["word"] for h in result["hits"]] == [
        "全网第一",
        "私信我",
        "私信我",
        "零风险",
        "加微信",
        "全网最低价",
        "扫码进群",
        "包治百病",
        "稳赚不赔",
    ]
    assert result["hits"][0]["start"] == 1
    assert {h["category"] for h in result["hits"]} == {
        "极限广告词",
        "平台引流限流词",
        "高风险违规词",
    }
    for hit in result["hits"]:
        assert fields[hit["field"]][hit["start"] : hit["end"]] == hit["word"]
    assert result["patch"] == {
        "标题 1": "🥇表现亮眼！",
        "笔记正文": "  留言，留言  ",
        "话题标签": "#有风险 #摄影",
        "首评": "留言",
        "卡片 1 · 标题": "当前售价",
        "卡片 2 · 正文": "留言交流",
        "长文正文": "## 观察\n不轻信**包治百病**，警惕存在亏损风险。\n",
    }


def test_literal_words_and_no_cascading():
    rules = SensitiveWords.model_validate(
        {
            "words": [
                {"category": "极限广告词", "word": "[A+]", "replacement": "例子"},
                {"category": "平台引流限流词", "word": "例子", "replacement": "样本"},
                {"category": "高风险违规词", "word": "人工复核"},
            ]
        }
    )
    result = rules.scan({"原文": "AAA[a+]例子[A+]", "引文": "人工复核"})
    assert result["patch"] == {"原文": "AAA例子样本例子"}
    assert result["hits"][-1]["replacement"] == ""
    assert rules.scan({"正文": "没有命中"}) == {"size": 3, "hits": [], "patch": {}}


def test_word_edits_affect_next_scan_only_after_saving(client):
    data = {"fields": {"标题": "独门妙招"}}
    original = client.get(URL).json()
    first = client.post(URL + "/scan", json=data).json()
    assert not first["hits"] and first["size"] == len(original["data"]["words"]) > 0
    yaml = "# 手动补充\nwords:\n  - {category: 极限广告词, word: 独门, replacement: 个人}\n"
    preview = client.post(URL + "/validate", json={"yaml": yaml})
    assert preview.status_code == 200 and client.get(URL).json() == original
    assert client.put(URL, json={"yaml": yaml}).json() == preview.json()
    assert PATH.read_text(encoding="utf-8") == yaml
    assert client.post(URL + "/scan", json=data).json()["patch"] == {"标题": "个人妙招"}
    assert client.put(URL, json={"yaml": "words: []"}).status_code == 200
    assert client.post(URL + "/scan", json=data).json() == {"size": 0, "hits": [], "patch": {}}


@pytest.mark.parametrize(
    "yaml",
    [
        "words: [{word: ' ', category: 极限广告词}]",
        "words: [{word: 例子, category: 未知分类}]",
        "words: [{word: 第一, category: 极限广告词, replacement: 第一}]",
        "words: [{word: QQ群, category: 平台引流限流词}, {word: qq群, category: 高风险违规词}]",
    ],
)
def test_invalid_changes_preserve_word_list(client, yaml):
    before = PATH.read_bytes()
    assert client.put(URL, json={"yaml": yaml}).status_code == 422
    assert PATH.read_bytes() == before
