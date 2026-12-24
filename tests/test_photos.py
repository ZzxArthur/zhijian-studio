from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from pipeline.models import Card
from pipeline.photos import (
    FALLBACK_DATA_URI,
    PHOTO_STYLES,
    delete_photo,
    list_photos,
    pick_photo_uris_for_cards,
    save_photo_bytes,
)
from pipeline.web.app import app

# 最小有效 JPEG 字节（带填充以满足 >512 字节检查）
SAMPLE_JPG = b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\x00" * 600 + b"\xff\xd9"


def test_photo_library_save_dedupe_pick_and_delete(tmp_path: Path):
    # 空库返回兜底 URI
    cards = [
        Card(kind="cover", title="深夜加班", body="办公桌和电脑"),
        Card(kind="body", title="第二页", body="喝咖啡"),
    ]
    assert pick_photo_uris_for_cards(cards, root=tmp_path) == [FALLBACK_DATA_URI, FALLBACK_DATA_URI]

    p1 = save_photo_bytes(
        SAMPLE_JPG, "workplace", filename="desk1.jpg", title="深夜办公", root=tmp_path
    )
    assert not p1["duplicate"]
    dup = save_photo_bytes(
        SAMPLE_JPG, "workplace", filename="desk1_copy.jpg", title="重复图", root=tmp_path
    )
    assert dup["duplicate"]

    p2 = save_photo_bytes(
        SAMPLE_JPG + b"extra2", "cafe_desk", filename="cafe.jpg", title="手冲咖啡", root=tmp_path
    )
    listing = list_photos(root=tmp_path)
    assert listing["total"] == 2
    assert listing["counts"]["workplace"] == 1
    assert listing["counts"]["cafe_desk"] == 1

    # 多页卡片应分配不重复的实拍 data URI
    uris = pick_photo_uris_for_cards(cards, root=tmp_path)
    assert len(uris) == 2
    assert uris[0].startswith("data:image/jpeg;base64,")
    assert uris[0] != uris[1]

    assert delete_photo(p1["id"], root=tmp_path)
    assert not delete_photo(p1["id"], root=tmp_path)
    assert list_photos(root=tmp_path)["total"] == 1
    assert delete_photo(p2["id"], root=tmp_path)


def test_photos_api_and_templates():
    client = TestClient(app)
    studio = client.get("/api/studio").json()
    for style in PHOTO_STYLES:
        assert style in studio["styles"]
        preview = client.get(f"/api/templates/{style}?kind=cover")
        assert preview.status_code == 200
        assert "data:image/" in preview.text

    res = client.get("/api/photos")
    assert res.status_code == 200
    assert "categories" in res.json()

    with patch("pipeline.web.photos.fetch_openverse_photos", return_value={"added": 2, "skipped": 0, "items": []}):
        fetched = client.post(
            "/api/photos/fetch",
            json={"query": "night street", "category": "city_night", "count": 4},
        )
        assert fetched.status_code == 200
        assert fetched.json()["added"] == 2
