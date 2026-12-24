"""本地语料库的查询、录入与批量预览。"""

import csv
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, UploadFile
from pydantic import ValidationError

from ..cli import DB
from ..storage import (
    Category,
    VaultInput,
    VaultItem,
    add_vault,
    connect,
    insert_vault_items,
    list_vault,
    parse_vault,
    update_vault,
)

router = APIRouter(prefix="/api/vault", tags=["语料库"])
DUPLICATE = "已有相同正文的语料，请修改后再保存。"
NOT_FOUND = "未找到这条语料，请刷新列表。"


@router.get("")
def search(
    category: Category | None = None,
    tag: str = "",
    q: str = "",
    sort: Literal["created_at", "used_count", "last_used_at"] = "created_at",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
):
    with closing(connect(DB)) as db:
        items = list_vault(db)
    counts = Counter(item.category for item in items)
    tags = sorted({tag for item in items for tag in item.tags})
    key = q.strip().casefold()
    matches = [
        item
        for item in items
        if (not category or item.category == category)
        and (not tag or tag in item.tags)
        and (
            not key
            or key
            in " ".join(
                [item.title, item.content, item.source, item.era_or_year, item.mood, *item.tags]
            ).casefold()
        )
    ]
    matches.sort(
        key=lambda item: ("" if getattr(item, sort) is None else getattr(item, sort), item.id),
        reverse=order == "desc",
    )
    offset = (page - 1) * page_size
    return {
        "page": page,
        "page_size": page_size,
        "items": matches[offset : offset + page_size],
        "total": len(matches),
        "counts": counts,
        "tags": tags,
        "unused": sum(item.used_count == 0 for item in items),
    }


@router.post("", status_code=201)
def add(item: VaultInput):
    with closing(connect(DB)) as db:
        item_id = add_vault(db, item)
    if not item_id:
        raise HTTPException(409, DUPLICATE)
    return {"id": item_id}


@router.post("/import")
def upload(file: UploadFile, preview: bool = True):
    try:
        items = parse_vault(file.file.read(), Path(file.filename or "").suffix)
    except ValidationError as exc:
        error = exc.errors(include_input=False)[0]
        location = error["loc"]
        row = f"第 {location[0] + 1} 条" if location and isinstance(location[0], int) else "文件"
        field = location[1] if len(location) > 1 else ""
        raise HTTPException(
            422,
            f"发现 {exc.error_count()} 处错误。{row}的 {field} 格式不正确，请检查必填字段与分类。",
        ) from exc
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "请使用 UTF-8 编码保存文件后再导入。") from exc
    except csv.Error as exc:
        raise HTTPException(422, f"CSV 解析失败，{exc}") from exc
    if not items:
        raise HTTPException(422, "没有找到可导入的语料，请检查文件内容。")
    with closing(connect(DB)) as db:
        if preview:
            existing = {row[0] for row in db.execute("SELECT fingerprint FROM vault")}
            new_count = len({item.fingerprint for item in items} - existing)
        else:
            new_count = insert_vault_items(db, items)
    return {
        "total": len(items),
        "new": new_count,
        "duplicates": len(items) - new_count,
        "preview": preview,
        "items": items[:3],
    }


@router.get("/{item_id}")
def read(item_id: int) -> VaultItem:
    with closing(connect(DB)) as db:
        for item in list_vault(db):
            if item.id == item_id:
                return item
    raise HTTPException(404, NOT_FOUND)


@router.put("/{item_id}")
def update(item_id: int, item: VaultInput):
    with closing(connect(DB)) as db:
        try:
            updated = update_vault(db, item_id, item)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, DUPLICATE) from exc
    if not updated:
        raise HTTPException(404, NOT_FOUND)
    return {"id": item_id}


@router.post("/{item_id}/reset")
def reset(item_id: int):
    with closing(connect(DB)) as db, db:
        cursor = db.execute(
            "UPDATE vault SET used_count=0,last_used_at=NULL WHERE id=?", (item_id,)
        )
        if not cursor.rowcount:
            raise HTTPException(404, NOT_FOUND)
    return {"id": item_id}


@router.delete("/{item_id}")
def delete(item_id: int):
    with closing(connect(DB)) as db, db:
        if not db.execute("DELETE FROM vault WHERE id=?", (item_id,)).rowcount:
            raise HTTPException(404, NOT_FOUND)
    return {"id": item_id}
