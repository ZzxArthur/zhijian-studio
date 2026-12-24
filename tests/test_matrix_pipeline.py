"""在隔离的临时工作台中验证入库、写稿、排版、归档和修改，绝不发信。"""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import get_args
from unittest.mock import patch
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from typer.testing import CliRunner

from pipeline import cli
from pipeline.models import TargetPlatform
from pipeline.web import app as web


@pytest.fixture
def studio(monkeypatch):
    with (
        TemporaryDirectory(dir=Path.cwd()) as folder,
        monkeypatch.context() as scope,
        patch.object(cli, "send_mail") as mail,
        patch.object(cli, "generate_draft") as generate,
        patch.object(cli, "select_material") as select,
        patch.object(cli, "collect") as collect,
    ):
        scope.chdir(folder)
        scope.setattr(web, "current", None)
        assert CliRunner().invoke(cli.app, ["init"]).exit_code == 0
        with TestClient(web.app) as session:
            yield session
        assert not any(mock.called for mock in (mail, generate, select, collect))


def test_radar_all_targets_to_archive(studio):
    targets = get_args(TargetPlatform)
    items = [
        {
            "title": f"How do you handle emails after work? ({i})",
            "content": "My manager sends messages before dinner.",
            "source_name": "r/AskReddit",
            "platform": "reddit",
            "url": f"https://www.reddit.com/r/AskReddit/comments/example{i}/",
            "top_comments": ["Can we leave that for tomorrow?"],
        }
        for i in range(len(targets))
    ]
    ids = studio.post("/api/radar/ingest", json=items).json()["ids"]
    assert len(ids) == len(targets)
    for count, (item_id, target) in enumerate(zip(ids, targets, strict=True), 1):
        params = {"radar_id": item_id, "target_platform": target, "mock_llm": True, "dry_run": True}
        response = studio.post("/api/run", json=params)
        assert response.status_code == 202, response.text
        job = studio.get("/api/jobs/" + response.json()["id"]).json()
        assert job["status"] == "success", job
        assert job["radar_id"] == item_id and job["target_platform"] == target
        path = f"/api/outputs/{job['output_id']}"
        issue = studio.get(path).json()
        assert issue["mock"] and issue["target_platform"] == target
        assert issue["radar"]["id"] == item_id and issue["radar"]["platform"] == "reddit"
        draft = issue["draft"]
        assert draft["brief"]["news_ids"] == [1] and not draft["brief"]["vault_ids"]
        assert "工作群" in issue["topic"]
        extra = draft["extra_platforms"]
        if target in ("xhs_spark", "xhs_cards"):
            assert extra is None
        elif target == "douyin":
            assert extra["douyin"] and len(extra["douyin"]["caption"]) <= 60
            assert extra["zhihu"] is None and extra["toutiao"] is None
        elif target == "zhihu":
            assert extra["zhihu"] and extra["zhihu"]["answer"].count("## ") == 3
            assert extra["douyin"] is None and extra["toutiao"] is None
        elif target == "toutiao":
            assert extra["toutiao"] and 150 <= len(extra["toutiao"]["body"]) <= 400
            assert extra["douyin"] is None and extra["zhihu"] is None
        elif target == "wechat":
            assert extra["wechat_summary"] == issue["wechat"]["summary"]
            assert extra["douyin"] is None and extra["zhihu"] is None and extra["toutiao"] is None
        else:
            assert extra["wechat_summary"] == issue["wechat"]["summary"]
            assert 150 <= len(extra["toutiao"]["body"]) <= 400
            assert extra["zhihu"]["answer"].count("## ") == 3
            assert len(extra["douyin"]["caption"]) <= 60
        if target == "xhs_spark":
            assert issue["style"] == "viral_quote" and issue["mode"] == "spark"
            assert len(issue["cards"]) == 1 and draft["cards"][0]["body"].count("==") == 2
        else:
            assert issue["mode"] == "hot" and 5 <= len(issue["cards"]) <= 7
        if target == "wechat":
            for key, size in [("lead", (900, 383)), ("square", (500, 500))]:
                with Image.open(BytesIO(studio.get(issue["covers"][key]).content)) as cover:
                    assert cover.size == size
        assert studio.get("/api/radar?status=used").json()["total"] == count

    history = studio.get("/api/outputs").json()
    assert {row["target_platform"] for row in history} == set(targets)
    old = next(row for row in history if row["target_platform"] == "douyin")
    path = f"/api/outputs/{old['id']}"
    issue = studio.get(path).json()
    extra = issue["draft"]["extra_platforms"]
    extra["douyin"]["caption"] = "下班后工作群弹出一句在吗，你回不回？"
    saved = studio.put(path, json={"extra_platforms": extra})
    assert saved.status_code == 200, saved.text
    assert studio.get(path).json()["draft"]["extra_platforms"] == extra
    with ZipFile(BytesIO(studio.get(saved.json()["zip"]).content)) as package:
        assert extra["douyin"]["caption"] in package.read("douyin.txt").decode()
        assert "zhihu.md" not in package.namelist()
        assert "toutiao.txt" not in package.namelist()
    with ZipFile(BytesIO(studio.get(path + "/cards.zip?page=3&page=1").content)) as selected:
        assert selected.namelist() == ["03.png", "01.png"]
        assert selected.read("03.png") == studio.get(issue["cards"][2]).content
    for invalid in ("page=0", "page=9", "page=1&page=1"):
        assert studio.get(path + "/cards.zip?" + invalid).status_code == 422


def test_radar_failure_keeps_material_new(studio):
    items = [{"title": "通勤的空座"}, {"title": "一个话题", "top_comments": ["博彩"]}]
    good, blocked = studio.post("/api/radar/ingest", json=items).json()["ids"]
    options = {"radar_id": good, "target_platform": "xhs_spark", "mock_llm": True, "dry_run": True}
    assert (
        studio.post("/api/run", json={**options, "target_platform": "unknown"}).status_code == 422
    )
    with patch.object(cli, "render_cards", side_effect=ValueError("排版失败")):
        assert studio.post("/api/run", json=options).status_code == 202
        failed = studio.get("/api/jobs/latest").json()
        assert failed["status"] == "failed" and "排版失败" in failed["logs"][-1]
    result = CliRunner().invoke(
        cli.app,
        [
            "run",
            "--radar-id",
            str(blocked),
            "--target-platform",
            "zhihu",
            "--dry-run",
            "--mock-llm",
        ],
    )
    assert result.exit_code != 0 and "禁用" in str(result.exception)
    assert studio.get("/api/radar?status=new").json()["total"] == 2
    assert not studio.get("/api/outputs").json()
