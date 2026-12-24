import json
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest
import yaml
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from pipeline import cli, generation, growth, ideas
from pipeline.ideas import Idea
from pipeline.models import Direction
from pipeline.storage import connect
from pipeline.web import app as web

KINDS = ("discussion", "philosophy", "rebuttal", "story")
BROWSE = "/api/ideas/browse"
STORY = {
    "kind": "story",
    "title": "最后一张返程票",
    "summary": "他捡到一张车票。失主已经进站。广播里喊出了他的名字。",
    "question": "你会追上那个人吗？",
    "tags": ["车站", "选择"],
    "style": "coast",
}


@pytest.fixture
def client(monkeypatch):
    with TemporaryDirectory(dir=Path.cwd()) as folder, monkeypatch.context() as scope:
        scope.chdir(folder)
        scope.setattr(web, "current", None)
        init = CliRunner().invoke(cli.app, ["init"])
        assert init.exit_code == 0, init.exception
        with TestClient(web.app) as session:
            yield session


def test_initial_library_size_and_distribution(client):
    seeds = client.get("/api/ideas").json()
    assert len(seeds) == 1000
    assert Counter(row["kind"] for row in seeds) == dict.fromkeys(KINDS, 250)
    for field in ("title", "summary", "question"):
        assert len({ideas._key(row[field]) for row in seeds}) == len(seeds)
    for row in seeds:
        item = Idea(**row)
        draft = generation.mock_draft("idea", item.title, [], None, item)
        assert draft.cards[-1].body == item.question
        assert draft.cards[0].body.startswith(ideas.KIND_LABELS[item.kind])


def test_idea_crud_favorites_and_reinit(client):
    seeds = client.get("/api/ideas").json()
    assert client.post("/api/ideas", json={**STORY, "summary": " "}).status_code == 422
    created = client.post("/api/ideas", json=STORY)
    assert created.status_code == 201 and created.json()["favorite"] is False
    key = created.json()["id"]
    path = f"/api/ideas/{key}"
    updated = {**STORY, "kind": "discussion", "style": "debate", "favorite": True}
    assert client.put(path, json=updated).json() == {**updated, "id": key}
    assert client.delete(f"/api/ideas/{seeds[0]['id']}").status_code == 204
    assert CliRunner().invoke(cli.app, ["init"]).exit_code == 0
    assert client.get("/api/ideas").json() == [*seeds[1:], {**updated, "id": key}]
    assert client.delete(path).status_code == 204
    assert client.put(path, json=updated).status_code == 404
    assert client.get("/api/ideas").json() == seeds[1:]


def test_template_preview_uses_selected_idea_without_archiving(client):
    key = client.post("/api/ideas", json={**STORY, "title": "<b>车票</b>"}).json()["id"]
    path = f"/api/templates/gazette?idea_id={key}"
    cover = client.get(path)
    assert cover.status_code == 200 and cover.headers["content-type"].startswith("text/html")
    assert "&lt;b&gt;车票&lt;/b&gt;" in cover.text
    assert "他捡到一张车票" in client.get(path + "&kind=body").text
    assert STORY["question"] in client.get(path + "&kind=ending").text
    assert client.get("/api/templates/unknown").status_code == 422
    assert client.delete(f"/api/ideas/{key}").status_code == 204
    assert client.get(path).status_code == 404
    assert client.get("/api/outputs").json() == []


def test_mock_run_uses_only_selected_story_and_archives_snapshot(client):
    selected = client.post("/api/ideas", json=STORY).json()
    with (
        patch.object(cli, "collect") as collect,
        patch.object(cli, "pick_vault") as pick,
        patch.object(cli, "generate_draft") as generate,
        patch.object(cli, "send_mail") as send,
    ):
        started = client.post("/api/run", json={"idea_id": selected["id"], "live_sources": True})
        assert started.status_code == 202
        job = client.get("/api/jobs/" + started.json()["id"]).json()
        assert job["status"] == "success", job
        collect.assert_not_called()
        pick.assert_not_called()
        generate.assert_not_called()
        send.assert_not_called()
    with closing(connect(cli.DB)) as db:
        assert db.execute("SELECT SUM(used_count) FROM vault").fetchone()[0] == 0
    path = "/api/outputs/" + job["output_id"]
    issue = client.get(path).json()
    assert issue["style"] == selected["style"] and issue["topic"] == selected["title"]
    draft = issue["draft"]
    assert issue["mock"] and draft["brief"]["mode"] == "idea"
    assert draft["brief"]["news_ids"] == draft["brief"]["vault_ids"] == []
    assert selected["summary"] in draft["xhs"]["body"] and "虚构故事" in draft["xhs"]["body"]
    assert selected["summary"] in issue["article_md"]
    assert draft["cards"][-1]["body"] == draft["article"]["question"] == selected["question"]
    assert client.delete(f"/api/ideas/{selected['id']}").status_code == 204
    preview = client.get("/api/templates/ink", params={"issue_id": issue["id"]})
    assert preview.status_code == 200 and selected["title"] in preview.text
    assert client.get(path).json()["style"] == "coast"
    rerender = client.post(path + "/render", json={"style": "debate"}).json()
    assert rerender["style"] == "debate" and rerender["draft"] == draft
    assert selected["title"] in rerender["materials"][0]
    assert selected["summary"] in client.get(rerender["email"]).text


def test_llm_receives_story_material_and_custom_topic(monkeypatch):
    idea = Idea(id=79, favorite=True, **STORY)
    topic = "从失主的视角写"
    config = Direction.model_validate(yaml.safe_load((cli.DEFAULTS / "direction.yaml").read_text()))
    result = generation.mock_draft("idea", topic, [], None, idea)
    monkeypatch.setenv("LLM_API_KEY", "test")
    monkeypatch.setenv("LLM_MODEL", "test")
    with patch.object(generation, "OpenAI") as api:
        create = api.return_value.__enter__.return_value.chat.completions.create
        create.return_value.choices[0].message.content = result.model_dump_json()
        assert (
            generation.generate_draft(config, "2026-12-12", "idea", topic, [], None, idea) == result
        )
    payload = json.loads(create.call_args.kwargs["messages"][1]["content"])
    assert payload["人工选题"] == topic and payload["模式"] == "idea"
    assert payload["新闻"] == [] and payload["语料"] is None
    assert payload["指定题材"] == {k: v for k, v in STORY.items() if k != "style"}


def test_upgrade_keeps_original_ids_edits_favorites_and_deletions(client):
    # 旧工作台只有最初的 36 条，没有扩库记录表和版本号。
    with closing(sqlite3.connect(ideas.DB)) as db, db:
        db.execute("DELETE FROM ideas WHERE id > 36")
        db.execute("DROP TABLE idea_growth")
        db.execute("PRAGMA user_version = 0")
    edited = client.put("/api/ideas/1", json={**STORY, "favorite": True}).json()
    assert client.delete("/api/ideas/2").status_code == 204
    old = client.get("/api/ideas").json()
    ideas.init_ideas()
    upgraded = client.get("/api/ideas").json()
    assert upgraded[:35] == old and upgraded[0] == edited
    assert len(upgraded) > 35 and all(row["id"] != 2 for row in upgraded)
    assert client.get(BROWSE, params={"scope": "favorite"}).json()["items"] == [edited]
    ideas.init_ideas()
    assert client.get("/api/ideas").json() == upgraded


def test_daily_selection_stays_fixed_and_rotates_by_kind(client):
    with patch.object(web.ideas, "datetime") as clock:
        clock.now.return_value = datetime(2026, 12, 31)
        today = client.get(BROWSE).json()
        assert client.get(BROWSE).json() == today
        clock.now.return_value = datetime(2027, 1, 1)
        tomorrow = client.get(BROWSE).json()
    for page in (today, tomorrow):
        assert page["total"] == 8
        assert Counter(item["kind"] for item in page["items"]) == dict.fromkeys(KINDS, 2)
    assert {i["id"] for i in today["items"]}.isdisjoint(i["id"] for i in tomorrow["items"])


def test_browse_search_pagination_and_empty_library(client):
    with closing(sqlite3.connect(ideas.DB)) as db, db:
        db.execute("DELETE FROM ideas")
    empty = client.get(BROWSE).json()
    assert empty["items"] == empty["tags"] == []
    assert not any(empty["counts"].values())
    for n in range(9):
        item = client.post("/api/ideas", json={**STORY, "title": f"车站 {n}"}).json()
    params = {"scope": "story", "tag": "车站", "q": "失主"}
    first = client.get(BROWSE, params=params).json()
    last = client.get(BROWSE, params={**params, "page": 99}).json()
    assert first["total"] == 9 and len(first["items"]) == 8
    assert last["page"] == 2 and len(last["items"]) == 1
    assert last["items"][0] not in first["items"]
    assert client.get(BROWSE, params={**params, "tag": "车"}).json()["total"] == 0
    lookup = client.get(BROWSE, params={"scope": "all", "q": f"#{item['id']}"})
    assert lookup.json()["items"] == [item]


def test_optional_growth_deduplicates_filters_and_calls_once_per_day(client, monkeypatch):
    initial = client.get(BROWSE).json()
    assert initial["auto"] is False and initial["growth"] is None
    day = date.fromisoformat(initial["day"])
    items = [
        {**STORY, "kind": kind, "title": f"候车室 {n}", "summary": f"第{n}班车", "favorite": True}
        for n, kind in enumerate(KINDS * 2)
    ]
    items[0]["title"] = initial["items"][0]["title"] + "！"
    items[1]["summary"] = items[2]["summary"] + "。"
    items[3]["tags"] = ["博彩"]
    monkeypatch.setenv("IDEAS_DAILY_AI", "1")
    with patch.object(growth, "request_json", return_value={"items": items}) as request:
        growth.grow(day)
        growth.grow(day)
        request.assert_called_once()
        result = client.get(BROWSE, params={"scope": "all", "q": "候车室"}).json()
        assert result["auto"] is True
        assert result["growth"] == {"day": day.isoformat(), "status": "done", "added": 5}
        assert result["counts"]["all"] == initial["counts"]["all"] + 5
        assert result["counts"]["favorite"] == initial["counts"]["favorite"]
        assert {row["title"] for row in result["items"]} >= {
            items[n]["title"] for n in (1, 4, 5, 6, 7)
        }
        assert not any("博彩" in row["tags"] for row in result["items"])
        request.return_value = {"items": []}
        growth.grow(day + timedelta(days=1))
        assert request.call_count == 2
        assert client.get(BROWSE).json()["counts"] == result["counts"]
