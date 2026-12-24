from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from pipeline.cli import DB
from pipeline.storage import connect, list_vault, mark_used
from pipeline.web.vault import router


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(router)
    with TemporaryDirectory(dir=Path.cwd()) as tmp, monkeypatch.context() as local:
        local.chdir(tmp)
        with TestClient(app) as test_client:
            yield test_client


def test_vault_edit_and_reset(client):
    note = {"category": "funny", "title": "开会", "content": "会议延期", "tags": "AI, 职场"}
    assert client.post("/api/vault", json=note).status_code == 201
    assert client.post("/api/vault", json={**note, "content": "会 议延期"}).status_code == 409
    assert client.post("/api/vault", json={**note, "used_count": 88}).status_code == 422
    path = "/api/vault/1"
    with closing(connect(DB)) as db:
        mark_used(db, [], list_vault(db)[0])
    before = client.get(path).json()
    assert before["tags"] == ["AI", "职场"]
    assert client.put(path, json={**note, "content": "会议取消"}).status_code == 200
    after = client.get(path).json()
    assert after["content"] == "会议取消"
    assert after["used_count"] == 1 and after["last_used_at"] == before["last_used_at"]
    assert after["created_at"] == before["created_at"]
    assert client.post("/api/vault", json=note).status_code == 201
    assert client.put(path, json=note).status_code == 409
    assert client.post(f"{path}/reset").status_code == 200
    reset = client.get(path).json()
    assert reset["used_count"] == 0 and reset["last_used_at"] is None
    assert client.delete(path).status_code == 200
    assert client.get(path).status_code == client.delete(path).status_code == 404


def test_filter_and_sort(client):
    notes = [
        ("funny", "开会", "AI,职场"),
        ("nostalgia", "磁带", "音乐,放学"),
        ("quote", "复读", "校园,放学"),
    ]
    for kind, name, tags in notes:
        client.post(
            "/api/vault", json={"category": kind, "title": name, "content": name, "tags": tags}
        )
    with closing(connect(DB)) as db:
        mark_used(db, [], list_vault(db)[1])
    result = client.get("/api/vault?tag=放学&sort=last_used_at&page_size=1&page=2").json()
    assert result["total"] == 2 and result["items"][0]["title"] == "复读"
    assert result["unused"] == 2 and result["counts"]["funny"] == 1
    assert client.get("/api/vault?category=funny&q=ai").json()["total"] == 1
    assert client.get("/api/vault?sort=used_count").json()["items"][0]["id"] == 2
    assert client.get("/api/vault?sort=created_at&order=asc").json()["items"][0]["id"] == 1
    assert client.get("/api/vault?page=0").status_code == 422


@pytest.mark.parametrize(
    "filename, text",
    [
        ("note.csv", "category,title,content\nquote,一,相同\nquote,二,相同\n"),
        ("note.md", "---\ncategory: quote\ntitle: 一\n---\n相同\n" * 2),
        (
            "note.json",
            (
                '[{"title":"一","category":"quote","content":"相同"},'
                '{"title":"二","category":"quote","content":"相同"}]'
            ),
        ),
    ],
)
def test_preview_then_import(client, filename, text):
    upload = {"file": (filename, text.encode("utf-8-sig"))}
    preview = client.post("/api/vault/import", files=upload).json()
    assert preview["new"] == preview["duplicates"] == 1 and preview["total"] == 2
    assert client.get("/api/vault").json()["total"] == 0
    assert client.post("/api/vault/import?preview=false", files=upload).json()["new"] == 1
    assert client.get("/api/vault").json()["total"] == 1
    assert client.post("/api/vault/import", files=upload).json()["duplicates"] == 2


def test_import_invalid_row(client):
    invalid = "category,title,content\nquote,一,正确\nunknown,二,无效\n"
    response = client.post("/api/vault/import?preview=false", files={"file": ("bad.csv", invalid)})
    assert response.status_code == 422 and "第 2 条" in response.json()["detail"]
    assert client.get("/api/vault").json()["total"] == 0
