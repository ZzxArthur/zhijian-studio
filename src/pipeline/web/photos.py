"""写实照片风格库接口：浏览、批量上传、Openverse 联网扩充与删除。"""

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import Field

from ..models import StrictModel
from ..photos import (
    PhotoCategory,
    delete_photo,
    fetch_openverse_photos,
    list_photos,
    save_photo_bytes,
    seed_starter_photos,
)

router = APIRouter(prefix="/api/photos", tags=["照片风格库"])


class FetchPhotosRequest(StrictModel):
    query: str = Field(min_length=1, max_length=80)
    category: PhotoCategory = "life_daily"
    count: int = Field(default=8, ge=1, le=20)


@router.get("")
def photos_index(
    category: PhotoCategory | None = None,
    q: str = Query(default="", max_length=60),
):
    return list_photos(category=category, q=q)


@router.post("/upload")
async def upload_photos(
    files: list[UploadFile] = File(...),
    category: PhotoCategory = Form("life_daily"),
    tags: str = Form(""),
):
    if not files:
        raise HTTPException(422, "请至少选择一张图片")
    tag_list = [t.strip() for t in tags.replace("，", ",").split(",") if t.strip()]
    added = []
    skipped = 0
    for upload in files[:30]:
        content = await upload.read()
        result = save_photo_bytes(
            content,
            category,
            filename=upload.filename or "photo.jpg",
            tags=tag_list or None,
            source="upload",
        )
        if result.get("duplicate"):
            skipped += 1
        else:
            added.append(result)
    return {"added": len(added), "skipped": skipped, "items": added}


@router.post("/fetch")
def fetch_photos(body: FetchPhotosRequest):
    return fetch_openverse_photos(body.query, body.category, body.count)


@router.post("/seed")
def seed_photos():
    return seed_starter_photos()


@router.delete("/{photo_id}")
def remove_photo(photo_id: str):
    if not delete_photo(photo_id):
        raise HTTPException(404, "未找到该照片")
    return {"deleted": photo_id}
