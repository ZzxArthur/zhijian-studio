from contextlib import closing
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
from pipeline.models import Style
from pipeline.storage import connect
from pipeline.web import app as web


@pytest.fixture
def client(monkeypatch):
    with TemporaryDirectory(dir=Path.cwd()) as folder, monkeypatch.context() as scope:
        scope.chdir(folder)
        scope.setattr(web, "current", None)
        assert CliRunner().invoke(cli.app, ["init"]).exit_code == 0
        with TestClient(web.app) as session:
            yield session


def test_mock_run_real_png_and_status(client):
    path = Path("config/direction.yaml")
    original = path.read_bytes()
    studio = client.get("/api/studio").json()
    assert len(studio["styles"]) == 21
    assert set(studio["styles"]) == set(get_args(Style))
    assert client.get("/api/jobs/latest").json() is None
    with patch.object(cli, "send_mail") as send, patch.object(cli, "generate_draft") as generate:
        response = client.post(
            "/api/run", json={"topic": "磁带", "mode": "nostalgia", "style": "editorial"}
        )
        assert response.status_code == 202 and response.json()["status"] == "running"
        task = client.get("/api/jobs/" + response.json()["id"]).json()
        assert task["status"] == "success", task
        assert task["stage"] == "done" and len(task["logs"]) >= 5
        assert task["output_id"] == studio["day"]
        assert client.get("/api/jobs/latest").json() == task
        assert not send.called and not generate.called
    assert path.read_bytes() == original
    issue = client.get("/api/outputs/" + task["output_id"]).json()
    assert issue["topic"] == "磁带" and issue["style"] == "editorial"
    assert issue["mock"] and len(issue["cards"]) == 5
    png = client.get(issue["cards"][0])
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    assert png.content.startswith(b"\x89PNG")
    assert client.get(issue["zip"]).content.startswith(b"PK")
    assert "磁带" in client.get(issue["email"]).text
    with closing(connect(cli.DB)) as db:
        assert db.execute("SELECT SUM(used_count) FROM vault").fetchone()[0] == 0


def test_run_validation_conflict_and_failure(client):
    invalid = client.post("/api/run", json={"style": "missing"})
    assert invalid.status_code == 422 and "style" in invalid.json()["detail"]
    assert client.get("/api/jobs/unknown").status_code == 404
    response = client.post("/api/run", json={"topic": "博彩"})
    job = client.get("/api/jobs/" + response.json()["id"]).json()
    assert job["status"] == "failed" and "禁用" in job["logs"][-1]
    assert client.get("/api/outputs").json() == []
    with patch.object(web, "current", web.Job(id="busy")):
        assert client.post("/api/run", json={}).status_code == 409


def test_spark_editor_and_single_image_package(client):
    studio = client.get("/api/studio").json()
    assert studio["spark_style"] == "viral_quote" and "viral_quote" not in studio["styles"]
    preview = "/api/templates/viral_quote"
    assert "<mark>" in client.get(preview).text
    assert client.get(preview + "?kind=body").status_code == 422
    options = {"mode": "spark", "style": "viral_quote"}
    with patch.object(cli, "collect") as fetch, patch.object(cli, "send_mail") as mail:
        assert client.post("/api/run", json=options).status_code == 202
        task = client.get("/api/jobs/latest").json()
        assert task["status"] == "success", task
        assert not fetch.called and not mail.called
    path = "/api/outputs/" + task["output_id"]
    issue = client.get(path).json()
    assert issue["style"] == "viral_quote" and issue["mode"] == "spark"
    assert len(issue["cards"]) == 1
    assert "公众号短稿" in client.get(issue["email"]).text
    original = issue["draft"]["cards"][0]
    card = {**original, "body": "原来==关掉闹钟==才算放假", "color": "#FFE8EE"}
    url = path + "/cards/1"
    assert client.put(url, json={**card, "color": "#ffffff"}).status_code == 422
    assert client.put(url, json={**card, "body": "没有标记的句子也要检查"}).status_code == 422
    assert client.put(url, json={k: v for k, v in card.items() if k != "color"}).status_code == 422
    assert client.post(path + "/render", json={"style": "editorial"}).status_code == 422
    updated = client.put(url, json=card).json()
    assert updated["cards"] != issue["cards"] and updated["zip"] != issue["zip"]
    assert updated["draft"]["cards"] == [card]
    assert "<mark>关掉闹钟</mark>" in client.get(preview, params={"issue_id": issue["id"]}).text
    png = client.get(updated["cards"][0]).content
    with Image.open(BytesIO(png)) as image:
        assert image.size == (1080, 1440) and image.getpixel((0, 0))[:3] == (255, 232, 238)
    with ZipFile(BytesIO(client.get(updated["zip"]).content)) as package:
        assert set(package.namelist()) == {"article.md", "xhs_post.txt", "cards/01.png"}
        assert package.read("cards/01.png") == png
        assert b"==" not in package.read("xhs_post.txt")
    xhs = issue["draft"]["xhs"]
    assert client.put(path, json={"xhs": {**xhs, "body": "太短"}}).status_code == 422
    note = {**xhs, "body": "早上睁眼先去摸手机，摸到一半才想起来今天放假。"}
    edited = client.put(path, json={"xhs": note, "cards": [{**card, "color": "#FFFCE0"}]}).json()
    assert edited["draft"]["xhs"] == note and edited["cards"] != updated["cards"]
    assert client.post(path + "/wechat/covers", json={}).json()["style"] == "editorial"


def test_serve_entry_point(client):
    with patch("uvicorn.run") as serve:
        result = CliRunner().invoke(cli.app, ["serve", "--port", "8123"])
        assert result.exit_code == 0, result.exception
        serve.assert_called_once_with("pipeline.web.app:app", host="127.0.0.1", port=8123)


def test_reuse_new_material_and_roll_metrics_to_version(client):
    import json

    issue_id = client.get("/api/studio").json()["day"]
    endpoint = "/api/outputs/" + issue_id
    client.post("/api/run", json={"idea_id": 1, "style": "whale"})
    original = client.get(endpoint).json()
    xhs = original["draft"]["xhs"]
    assert len(xhs["title_formulas"]) == len(xhs["titles"]) >= 3
    assert 2 <= len(xhs["first_comments"]) <= 3 and 80 <= len(xhs["short_post"]) <= 150
    client.put(
        "/api/metrics/" + issue_id + "/xiaohongshu", json={"status": "published", "likes": 5}
    )
    assert client.post("/api/run", json={"reuse_id": "bad"}).status_code == 404
    args = {"reuse_id": issue_id}
    with patch.object(cli, "mock_draft", wraps=cli.mock_draft) as mock:
        assert client.post("/api/run", json=args).status_code == 202
        assert client.get("/api/jobs/latest").json()["status"] == "success"
        assert mock.call_args.kwargs["structure"] == original["structure"]
    current, old = client.get("/api/outputs").json()
    assert current["mode"] == original["mode"] and current["style"] == "whale"
    assert current["topic"] != original["topic"] and current["metrics"] == {}
    assert old["metrics"]["xiaohongshu"]["likes"] == 5 and old["id"].startswith(issue_id + "~")
    saved = json.loads((Path("outputs") / issue_id / "sources.json").read_text())
    assert saved["structure_reference"] == original["structure"] and saved["idea"]["id"] != 1
