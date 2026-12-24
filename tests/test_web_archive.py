import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from pipeline.cli import DEFAULTS
from pipeline.mailer import build_package
from pipeline.models import Draft
from pipeline.web.app import app
from pipeline.web.metrics import all_metrics

DAY = "2026-06-18"
VERSION = "074011-021100"
CURRENT = "/api/outputs/" + DAY
OLDER = CURRENT + "~" + VERSION


@pytest.fixture
def archive(monkeypatch):
    with TemporaryDirectory(dir=Path.cwd()) as tmp, monkeypatch.context() as ctx:
        ctx.chdir(tmp)
        output = Path("outputs") / DAY
        (output / "cards").mkdir(parents=True)
        (output / "illustrations").mkdir()
        Image.new("RGB", (3, 4), "red").save(output / "illustrations/01.png")
        data = (DEFAULTS / "nostalgia.json").read_bytes()
        (output / "draft.json").write_bytes(data)
        draft = Draft.model_validate_json(data)
        cards = []
        for i in range(len(draft.cards)):
            path = output / "cards" / f"{i + 1:02}.png"
            Image.new("RGB", (30, 40), "orange").save(path)
            cards.append(path)
        sources = {"day": DAY, "mock": True, "style": "retro_paper", "news": [], "vault": None}
        (output / "sources.json").write_text(json.dumps(sources), encoding="utf-8")
        build_package(output, draft, cards, DAY, "测试", [], None, True)
        Path("config").mkdir()
        shutil.copyfile(DEFAULTS / "direction.yaml", "config/direction.yaml")
        shutil.copytree(
            output, output / "versions" / VERSION, ignore=shutil.ignore_patterns("versions")
        )
        with TestClient(app, client=("127.0.0.1", 50000)) as client:
            yield client, output


@pytest.mark.parametrize(
    ("system", "command", "target"),
    [("Linux", "xdg-open", "cards"), ("Darwin", "open", "wechat"), ("Windows", "explorer", "root")],
)
def test_open_archive_folder(archive, system, command, target):
    client, output = archive
    revision = output / "versions" / VERSION
    (revision / "wechat").mkdir()
    directory = revision if target == "root" else revision / target
    with (
        patch("pipeline.web.archive.platform.system", return_value=system),
        patch("pipeline.web.archive.subprocess.Popen") as start,
    ):
        response = client.post(OLDER + "/open-folder", json={"target": target})
        assert response.status_code == 200
        assert "message" in response.json()
        start.assert_called_once_with([command, str(directory.resolve())])


def test_open_folder_requires_direct_loopback(archive):
    local, output = archive
    url = CURRENT + "/open-folder"
    body = {"target": "cards"}
    with patch("pipeline.web.archive.subprocess.Popen") as start:
        with TestClient(app, client=("192.0.2.9", 50001)) as remote:
            assert remote.post(url, json=body).status_code == 403
        headers = {"X-Forwarded-For": "127.0.0.1"}
        assert local.post(url, json=body, headers=headers).status_code == 403
        start.assert_not_called()
        with TestClient(app, client=("::1", 50002)) as ipv6:
            assert ipv6.post(url, json=body).status_code == 200
        assert start.call_args.args[0][1] == str((output / "cards").resolve())
        start.side_effect = FileNotFoundError()
        assert local.post(url, json=body).status_code == 503


def test_open_folder_rejects_invalid_paths_and_links(archive):
    client, output = archive
    url = CURRENT + "/open-folder"
    with patch("pipeline.web.archive.subprocess.Popen") as start:
        assert client.post(url, json={"target": "../config"}).status_code == 422
        assert client.post(url, json={"target": "cards", "path": "/"}).status_code == 422
        assert client.post(url, json={"target": "wechat"}).status_code == 404
        bad_id = CURRENT + "~oops/open-folder"
        assert client.post(bad_id, json={"target": "root"}).status_code == 404
        (output / "wechat").symlink_to(Path("config").resolve(), target_is_directory=True)
        assert client.post(url, json={"target": "wechat"}).status_code == 403
        start.assert_not_called()


def test_extension_path_and_read_cors(archive):
    client, _ = archive
    origin = "chrome-extension://" + "a" * 32
    headers = {"Origin": origin}
    studio = client.get("/api/studio", headers=headers)
    assert studio.json()["extension_path"] == str(Path("extension").resolve())
    assert studio.headers["access-control-allow-origin"] == origin
    image = client.get(f"/outputs/{DAY}/cards/01.png", headers=headers)
    assert image.status_code == 200 and image.headers["access-control-allow-origin"] == origin
    site = client.get("/api/studio", headers={"Origin": "https://example.org"})
    assert "access-control-allow-origin" not in site.headers
    headers["Access-Control-Request-Method"] = "POST"
    assert client.options(CURRENT + "/open-folder", headers=headers).status_code == 400


def test_list_archive_and_save_selected_revision(archive):
    client, output = archive
    items = client.get("/api/outputs").json()
    assert [item["id"] for item in items] == [DAY, DAY + "~" + VERSION]
    assert items[1]["cards"][0].startswith(f"/outputs/{DAY}/versions/{VERSION}/cards/01.png")
    assert client.get(CURRENT + "~unknown").status_code == 404
    original = client.get(OLDER).json()
    md = original["article_md"]
    xhs = original["draft"]["xhs"]
    xhs["body"] = "一段微调后的笔记"
    xhs["titles"].reverse()
    titles = original["draft"]["article"]["titles"]
    revised_md = md.replace(titles[0], titles[2], 1).replace("文具盒", "铅笔盒", 1)
    edited = client.put(OLDER, json={"xhs": xhs, "article_md": revised_md})
    assert edited.status_code == 200
    assert edited.json()["article_md"] == revised_md
    assert client.get(CURRENT).json()["article_md"] == md
    older = output / "versions" / VERSION
    assert "一段微调后的笔记" in (older / "email_preview.html").read_text("utf-8")
    assert (older / "xhs_post.txt").read_text("utf-8").startswith(xhs["titles"][0])
    with ZipFile(older / "publish.zip") as contents:
        assert contents.read("article.md").decode() == revised_md
        assert "一段微调后的笔记" in contents.read("xhs_post.txt").decode()
        assert "illustrations/01.png" in contents.namelist()
    assert client.put(OLDER, json={"article_md": "# 缺少章节"}).status_code == 422
    assert client.get(OLDER).json()["article_md"] == revised_md


@pytest.mark.parametrize("index", [0, 1], ids=["current", "older"])
def test_delete_only_selected_issue_and_its_metrics(archive, index):
    client, output = archive
    items = client.get("/api/outputs").json()
    target, keep = items[index], items[1 - index]
    for item in items:
        for platform in ("xiaohongshu", "wechat"):
            path = f"/api/metrics/{item['id']}/{platform}"
            assert client.put(path, json={"status": "published"}).status_code == 200
    personal = output / "备忘.txt"
    personal.write_text("保留", encoding="utf-8")
    url = "/api/outputs/" + target["id"]
    data = {"version": target["version"], "confirm": True}
    original_zip = client.get(target["zip"]).content
    assert client.request("DELETE", url, json=data).status_code == 204
    assert client.request("DELETE", url, json=data).status_code == 404
    assert client.get(url).status_code == client.get(target["cards"][0]).status_code == 404
    assert [item["id"] for item in client.get("/api/outputs").json()] == [keep["id"]]
    assert client.get(keep["cards"][0]).status_code == 200
    assert personal.read_text("utf-8") == "保留"
    [deleted] = Path("data/trash").iterdir()
    assert (deleted / "publish.zip").read_bytes() == original_zip
    assert (deleted / "illustrations/01.png").is_file()
    metrics = json.loads((deleted / "metrics.json").read_text("utf-8"))
    assert {row["platform"] for row in metrics} == {"xiaohongshu", "wechat"}
    assert all(row["issue_id"] == target["id"] for row in metrics)
    assert not (deleted / "versions").exists()
    assert not all_metrics(target["id"])
    assert set(all_metrics(keep["id"])[keep["id"]]) == {"xiaohongshu", "wechat"}


def test_delete_requires_confirmation_and_current_version(archive):
    client, _ = archive
    current, older = client.get("/api/outputs").json()
    assert isinstance(current["version"], str)
    data = {"version": current["version"]}
    for invalid in (data, {**data, "confirm": False}, {"confirm": True}):
        assert client.request("DELETE", CURRENT, json=invalid).status_code == 422
    updated = client.get(CURRENT).json()["draft"]["xhs"]
    updated["body"] = "编辑后的正文"
    assert client.put(CURRENT, json={"xhs": updated}).status_code == 200
    data["confirm"] = True
    assert client.request("DELETE", CURRENT, json=data).status_code == 409
    assert client.get(CURRENT).json()["draft"]["xhs"] == updated
    assert client.get("/api/outputs").json()[1] == older


def test_rerender_and_confirmed_resend(archive):
    client, output = archive
    with patch("pipeline.web.archive.send_mail") as send:
        assert client.post(CURRENT + "/resend", json={"confirm": False}).status_code == 422
        send.assert_not_called()
        old_draft = client.get(CURRENT).json()["draft"]
        rendered = client.post(CURRENT + "/render", json={"style": "editorial"})
        assert rendered.status_code == 200
        assert rendered.json()["style"] == "editorial"
        assert rendered.json()["draft"] == old_draft
        with Image.open(output / "cards/01.png") as cover:
            assert cover.size == (1080, 1440)
        with ZipFile(output / "publish.zip") as contents:
            assert contents.read("cards/01.png") == (output / "cards/01.png").read_bytes()
        assert client.post(CURRENT + "/resend", json={"confirm": True}).status_code == 200
        send.assert_called_once()
    assert not list(output.glob(".review-*"))


def test_edit_one_card_preserves_other_pages_and_history(archive):
    from pipeline.render import render_cards

    client, output = archive
    folder = output / "versions" / VERSION
    before = client.get(OLDER).json()
    assert before["draft"]["xhs"]["first_comments"] == []
    assert not before["draft"]["xhs"]["short_post"]
    assert before["structure"] and before["topic"] not in before["structure"]
    originals = {
        p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in (folder / "cards").glob("*.png")
    }
    data = {"kind": "body", "title": "铅笔的另一头", "body": "哪里能买到一盘空白磁带？"}
    endpoint = OLDER + "/cards/2"
    assert client.put(OLDER + "/cards/0", json=data).status_code == 404
    assert client.put(OLDER + "/cards/1", json=data).status_code == 422
    assert client.put(endpoint, json={**data, "body": "满" * 61}).status_code == 422
    with patch("pipeline.web.archive.render_cards", wraps=render_cards) as render:
        response = client.put(endpoint, json=data)
        assert response.status_code == 200, response.text[:400]
        assert render.call_count == 1 and render.call_args.kwargs["numbers"] == {2}
        assert len(render.call_args.args[0]) == len(before["cards"])
    after = client.get(OLDER).json()
    assert [i for i, (a, b) in enumerate(zip(before["cards"], after["cards"]), 1) if a != b] == [2]
    assert before["zip"] != after["zip"] and before["email"] != after["email"]
    assert after["draft"]["cards"][1] == data
    with ZipFile(folder / "publish.zip") as pack:
        for path in (folder / "cards").glob("*.png"):
            assert pack.read("cards/" + path.name) == path.read_bytes()
            if path.stem != "02":
                assert originals[path.name] == (path.stat().st_mtime_ns, path.read_bytes())
            else:
                assert Image.open(path).size == (1080, 1440)
    assert client.get(CURRENT).json()["draft"] == before["draft"]


def test_bulk_replacements_update_only_changed_cards(archive):
    client, output = archive
    before = client.get(CURRENT).json()
    draft = before["draft"]
    draft["cards"][0]["title"] = "封面更新"
    draft["cards"][-1]["body"] = "换成你，会怎么做？"
    draft["xhs"]["body"] = "核对后的正文"
    response = client.put(CURRENT, json={"cards": draft["cards"], "xhs": draft["xhs"]})
    assert response.status_code == 200
    after = response.json()
    assert after["cards"][1:-1] == before["cards"][1:-1]
    assert after["cards"][0] != before["cards"][0]
    assert after["cards"][-1] != before["cards"][-1]
    assert after["draft"] == draft
    assert "核对后的正文" in (output / "xhs_post.txt").read_text()


def test_wechat_defaults_metadata_covers_and_revision_isolation(archive):
    client, output = archive
    old = client.get(OLDER).json()
    assert old["wechat"] == {
        "author": "日常存档",
        "original": False,
        "theme": "magazine",
        "summary": old["draft"]["article"]["lead"][:120],
    }
    assert old["covers"] is None and not (output / "wechat").exists()
    data = {"author": "兰舟", "summary": "茶" * 120, "theme": "green", "original": True}
    markdown = "# " + "雨" * 64 + "\n" + old["article_md"].split("\n", 1)[1]
    saved = client.put(OLDER, json={"wechat": data, "article_md": markdown})
    assert saved.status_code == 200, saved.text[:400]
    assert client.get(OLDER).json()["wechat"] == data
    assert client.get(CURRENT).json()["wechat"] == old["wechat"]
    for invalid in ({"theme": "unknown"}, {"summary": "花" * 121}):
        assert client.put(OLDER, json={"wechat": {**data, **invalid}}).status_code == 422
    endpoint = OLDER + "/wechat/covers"
    first = client.post(endpoint, json={})
    assert first.status_code == 200, first.text[:400]
    assert first.json()["title"] == "雨" * 64
    covers = client.post(endpoint, json={"title": "小巷听雨", "style": "whale"}).json()
    assert covers["lead"] != first.json()["lead"]
    assert covers["title"] == "小巷听雨" and covers["style"] == "whale"
    assert client.get(OLDER).json()["covers"] == covers
    assert client.post(endpoint, json={"title": "太" * 65}).status_code == 422
    directory = output / "versions" / VERSION / "wechat"
    with ZipFile(directory / "covers.zip") as pack:
        for key, size in (("lead", (900, 383)), ("square", (500, 500))):
            path = directory / (key + ".png")
            assert covers[key].startswith("/" + path.as_posix() + "?v=")
            assert path.read_bytes() == pack.read(path.name)
            with Image.open(path) as image:
                assert image.size == size and image.format == "PNG"
    assert not (output / "wechat").exists()
    assert client.get(OLDER).json()["wechat"] == data
    for platform, expected in (("wechat", "whale"), ("xiaohongshu", "retro_paper")):
        url = f"/api/metrics/{DAY}~{VERSION}/{platform}"
        metric = client.put(url, json={"status": "published"})
        assert metric.json()["published_style"] == expected


def test_reorder_cover_and_ending_with_text_changes(archive):
    client, output = archive
    before = client.get(CURRENT).json()
    cards = before["draft"]["cards"]
    order = list(range(1, len(cards) + 1))
    for bad in ([], order[:-1], [1] * len(cards), [0, *order[1:]]):
        assert client.put(CURRENT, json={"card_order": bad}).status_code == 422
    assert before == client.get(CURRENT).json()
    order[0], order[-1] = order[-1], order[0]
    cards[-1]["title"] = "接下来的一天"
    xhs = {**before["draft"]["xhs"], "body": "字" * 1000, "hashtags": []}
    saved = client.put(CURRENT, json={"cards": cards, "card_order": order, "xhs": xhs})
    assert saved.status_code == 200, saved.text[:300]
    after = client.get(CURRENT).json()
    assert after["draft"]["xhs"] == xhs
    result = after["draft"]["cards"]
    assert result[0] == {**cards[-1], "kind": "cover"} and result[-1] == {
        **cards[0],
        "kind": "ending",
    }
    assert after["cards"][1:-1] == before["cards"][1:-1]
    with ZipFile(output / "publish.zip") as pack:
        for i in (1, len(cards)):
            name = f"cards/{i:02}.png"
            assert pack.read(name) == (output / name).read_bytes()
    assert client.put(CURRENT, json={"xhs": {**xhs, "body": "字" * 1001}}).status_code == 422
