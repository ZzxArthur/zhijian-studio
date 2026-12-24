from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from pipeline.cli import DEFAULTS
from pipeline.web.config import router


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(router)
    with TemporaryDirectory(dir=Path.cwd()) as tmp, monkeypatch.context() as scope:
        scope.chdir(tmp)
        Path("config").mkdir()
        for name in ("direction.yaml", "sources.yaml"):
            copyfile(DEFAULTS / name, Path("config") / name)
        with TestClient(app) as browser:
            yield browser


@pytest.mark.parametrize("name", ["direction", "sources"])
def test_read_preview_commit(client, name):
    path = Path(f"config/{name}.yaml")
    url = f"/api/config/{name}"
    initial = path.read_text("utf-8")
    current = client.get(url).json()
    assert current["yaml"] == initial
    if name == "direction":
        assert current["data"]["schedule"]["6"] == "nostalgia"
        text = initial.replace('manual_topic: ""', 'manual_topic: "旧钢笔"')
    else:
        text = initial.replace("enabled: false", "enabled: true")
    text = "# 保留本行\n" + text
    check = client.post(f"{url}/validate", json={"yaml": text})
    assert check.status_code == 200 and path.read_text("utf-8") == initial
    response = client.put(url, json={"yaml": text})
    assert response.status_code == 200 and path.read_text("utf-8") == text
    assert response.json() == check.json() == client.get(url).json()
    assert not any(path.parent.glob(".edit-*"))


@pytest.mark.parametrize(
    "name,changes",
    [
        ("sources", {"sources": [{"name": "非法来源", "kind": "rss", "url": "file:///a"}]}),
        ("direction", {"weights": {"hot": 0}}),
        ("direction", {"schedule": {8: "hot"}}),
        ("direction", {"unsupported": "拒绝未知字段"}),
    ],
)
def test_invalid_config_leaves_original(client, name, changes):
    path = Path(f"config/{name}.yaml")
    initial = path.read_text("utf-8")
    modified = yaml.safe_dump(yaml.safe_load(initial) | changes, allow_unicode=True)
    for candidate in [modified, "invalid: ["]:
        response = client.put(f"/api/config/{name}", json={"yaml": candidate})
        assert response.status_code == 422 and response.json()["detail"]
    assert path.read_text("utf-8") == initial
    assert client.put("/api/config/other", json={"yaml": initial}).status_code == 422
