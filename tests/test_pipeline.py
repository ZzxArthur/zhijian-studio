import json
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest
import yaml
from PIL import Image
from typer.testing import CliRunner

from pipeline import cli
from pipeline.generation import mock_draft
from pipeline.models import Direction
from pipeline.storage import News, connect, list_vault

runner = CliRunner()


@pytest.fixture
def workspace(monkeypatch):
    with TemporaryDirectory(dir=Path.cwd()) as tmp, monkeypatch.context() as context:
        context.chdir(tmp)
        assert runner.invoke(cli.app, ["init"]).exit_code == 0
        yield Path(tmp)


def test_rotation_and_topic_precedence(workspace):
    config = Direction.model_validate(
        yaml.safe_load(Path("config/direction.yaml").read_text("utf-8"))
    )
    config.schedule = {6: "nostalgia"}
    config.weights = {"hot": 1}
    news = News(title="嫦娥七号", url="https://example.org/moon", source="示例")
    with closing(connect(cli.DB)) as db, patch.object(cli, "collect", return_value=[news]):
        assert cli.select_material(db, config, "auto", "", 6, False, False)[0] == "nostalgia"
        assert cli.select_material(db, config, "auto", "", 1, False, False)[0] == "hot"
        assert cli.select_material(db, config, "auto", "嫦娥七号", 6, False, False) == (
            "hot",
            [news],
            None,
        )
        assert cli.select_material(db, config, "auto", "倒带", 1, False, False)[2].id == 1
        with pytest.raises(ValueError, match="禁用"):
            cli.select_material(db, config, "auto", "博彩", 6, False, False)
        with pytest.raises(ValueError, match="没有匹配"):
            cli.select_material(db, config, "hot", "不存在", 6, False, False)


def test_cli_mock_and_revision(workspace):
    path = workspace / "config/direction.yaml"
    path.write_text(
        path.read_text("utf-8").replace('manual_topic: ""', 'manual_topic: "会议纪要"'),
        encoding="utf-8",
    )
    assert runner.invoke(cli.app, ["init"]).exit_code == 0
    args = ["run", "--mode", "hybrid", "--dry-run", "--mock-llm"]
    with patch.object(cli, "send_mail") as send, patch.object(cli, "collect") as collect:
        result = runner.invoke(cli.app, args)
        assert result.exit_code == 0, result.exception
        output = next((workspace / "outputs").iterdir())
        draft = json.loads((output / "draft.json").read_text("utf-8"))
        assert draft["brief"]["topic"] == "会议纪要"
        assert draft["brief"]["vault_ids"] == [10]
        with Image.open(output / "cards/01.png") as img:
            assert img.size == (1080, 1440)
        (output / "wechat").mkdir()
        (output / "wechat/lead.png").write_bytes(b"first edition cover")
        result = runner.invoke(cli.app, [*args, "--topic", "倒带"])
        assert result.exit_code == 0, result.exception
        revision = next((output / "versions").iterdir())
        assert (revision / "publish.zip").is_file()
        assert (revision / "wechat/lead.png").read_bytes() == b"first edition cover"
        assert not (output / "wechat").exists()
        assert json.loads((output / "sources.json").read_text("utf-8"))["vault"]["id"] == 1
        assert not collect.called and not send.called
    with closing(connect(cli.DB)) as db:
        assert len(list_vault(db)) == 10 and not any(v.used_count for v in list_vault(db))


def test_spark_cli_rotates_only_after_archive(workspace):
    args = ["run", "--mode", "spark", "--dry-run", "--mock-llm"]
    with patch.object(cli, "render_cards", side_effect=ValueError("排版失败")):
        assert runner.invoke(cli.app, args).exit_code != 0
    for index, name in enumerate(
        ("生活微共鸣", "脑洞搞笑提问", "集体怀旧", "日常轻争议", "生活微共鸣")
    ):
        run = runner.invoke(cli.app, args + (["--idea-id", "2"] if index == 1 else []))
        assert run.exit_code == 0, run.exception
        output = next((workspace / "outputs").iterdir())
        sources = json.loads((output / "sources.json").read_text("utf-8"))
        assert sources["spark_formula"] == name
        assert sources["style"] == "viral_quote"
        assert bool(sources["idea"]) == (index == 1)
        assert list((output / "cards").iterdir()) == [output / "cards/01.png"]
    assert len(list((output / "versions").iterdir())) == 4
    with closing(connect(cli.DB)) as db:
        assert not any(v.used_count for v in list_vault(db))


def test_spark_material_fallback(workspace):
    config = Direction.model_validate(
        yaml.safe_load(Path("config/direction.yaml").read_text("utf-8"))
    )
    news = News(title="校园合唱", url="https://example.org/song", source="示例")
    with closing(connect(cli.DB)) as db, patch.object(cli, "collect", return_value=[news]) as fetch:
        assert (
            cli.select_material(db, config, "spark", "", 1, False, False, spark_index=2)[2].id == 5
        )
        fetch.assert_not_called()
        assert cli.select_material(db, config, "spark", "合唱", 1, False, False) == (
            "spark",
            [news],
            None,
        )
        assert cli.select_material(db, config, "spark", "倒带", 1, False, False)[2].id == 1
        assert cli.select_material(db, config, "spark", "公交车", 1, False, False) == (
            "spark",
            [],
            None,
        )


def test_only_mark_sources_after_delivery(workspace, monkeypatch):
    # 此用例模拟正式投递流程，避免二轮润色使用本机模型账号。
    monkeypatch.setenv("LLM_POLISH", "off")
    news = [
        News(title=f"磁带收藏 {i}", url=f"https://example.org/{i}", source="示例") for i in (1, 2)
    ]
    args = ["run", "--mode", "hybrid", "--topic", "磁带"]
    with (
        patch.object(cli, "collect", return_value=news),
        patch.object(
            cli, "generate_draft", side_effect=lambda c, d, *a, **kw: mock_draft(*a, **kw)
        ),
        patch.object(cli, "render_cards", return_value=[]),
        patch.object(cli, "send_mail", side_effect=[RuntimeError("投递异常"), None]) as send,
        closing(connect(cli.DB)) as db,
    ):
        assert runner.invoke(cli.app, [*args, "--dry-run"]).exit_code == 0
        assert not send.called
        failed = runner.invoke(cli.app, args)
        assert str(failed.exception) == "投递异常"
        assert list_vault(db)[0].used_count == 0
        assert db.execute("select count(reported_at) from news_history").fetchone()[0] == 0
        assert runner.invoke(cli.app, args).exit_code == 0
        assert list_vault(db)[0].used_count == 1
        assert db.execute("select count(reported_at) from news_history").fetchone()[0] == 1
        assert send.call_args.args[0].archive.is_file()
