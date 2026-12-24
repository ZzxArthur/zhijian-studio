"""管理四个平台的真实样本与写作规则。"""

import csv
import json
import os
import sqlite3
from contextlib import closing
from io import StringIO
from pathlib import Path
from typing import Literal, get_args

from fastapi import APIRouter, HTTPException, Query, Request
from openai import OpenAIError
from pydantic import Field
from starlette.datastructures import UploadFile

from ..models import StrictModel
from ..skill_daily import PLATFORMS, DailyMode, daily_status
from ..skills import (
    JSON_FIELDS,
    Playbook,
    Sample,
    import_samples,
    learn,
    parse_samples,
    save_playbook,
    training_set,
)
from ..storage import DB, SkillPlatform, connect

router = APIRouter(prefix="/api/skills", tags=["爆款学习"])
NOT_FOUND = "没有找到这条样本，请刷新列表。"


@router.get("/daily")
def schedule():
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    timer = config / "systemd/user/timers.target.wants/zhijian-skills.timer"
    with closing(connect(DB)) as db:
        return {
            "timer_enabled": timer.is_file(),
            "platforms": {p: daily_status(db, p) for p in PLATFORMS},
        }


class DailyOptions(StrictModel):
    mode: DailyMode


@router.put("/daily/{platform}")
def update_schedule(platform: SkillPlatform, options: DailyOptions):
    with closing(connect(DB)) as db, db:
        db.execute(
            """INSERT INTO skill_daily(platform,mode) VALUES (?,?)
               ON CONFLICT(platform) DO UPDATE SET mode=excluded.mode""",
            (platform, options.mode),
        )
        return daily_status(db, platform)


@router.get("/samples")
def samples(
    platform: SkillPlatform | None = None,
    q: str = "",
    sort: Literal["likes", "created_at"] = "likes",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
):
    clauses, values = [], []
    if platform:
        clauses.append("platform=?")
        values.append(platform)
    if q.strip():
        clauses.append("instr(lower(title||' '||body||' '||tags),lower(?))>0")
        values.append(q.strip())
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with closing(connect(DB)) as db:
        counts = dict.fromkeys(get_args(SkillPlatform), 0)
        counts.update(db.execute("SELECT platform, COUNT(*) FROM viral_samples GROUP BY platform"))
        total = db.execute("SELECT COUNT(*) FROM viral_samples" + where, values).fetchone()[0]
        rows = db.execute(
            f"""SELECT id,platform,title,body,likes,comments_count,tags,
                       COALESCE(source_url,'') AS source_url,created_at FROM viral_samples{where}
                ORDER BY {sort} {order},id DESC LIMIT ? OFFSET ?""",
            (*values, page_size, (page - 1) * page_size),
        )
        items = [{**dict(row), "tags": json.loads(row["tags"])} for row in rows]
    return {"items": items, "counts": counts, "total": total, "page": page, "page_size": page_size}


@router.post("/samples/import")
async def upload(request: Request, platform: SkillPlatform | None = None):
    if request.headers.get("content-type", "").startswith("multipart/form-data"):
        async with request.form() as form:
            file = form.get("file")
            if not isinstance(file, UploadFile):
                raise HTTPException(422, "请选择要导入的 CSV 或 JSON 文件。")
            suffix = Path(file.filename or "").suffix.lower()
            if suffix not in {".csv", ".json"}:
                raise HTTPException(422, "文件须为 CSV 或 JSON 格式。")
            text = (await file.read()).decode("utf-8-sig")
            if suffix == ".csv":
                try:
                    records = list(csv.DictReader(StringIO(text, newline="")))
                except csv.Error as exc:
                    raise HTTPException(422, f"无法读取 CSV 文件，{exc}") from exc
            else:
                records = json.loads(text)
            platform = platform or form.get("platform")
    else:
        records = await request.json()
    items = parse_samples(records, platform)
    with closing(connect(DB)) as db, db:
        return import_samples(db, items)


@router.put("/samples/{sample_id}")
def edit(sample_id: int, sample: Sample):
    with closing(connect(DB)) as db, db:
        try:
            cursor = db.execute(
                """UPDATE viral_samples SET platform=:platform,title=:title,body=:body,likes=:likes,
                   comments_count=:comments_count,tags=:tags,source_url=:source_url,
                   source_key=:source_key WHERE id=:id""",
                {**sample.values(), "id": sample_id},
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, "已有相同链接或同平台同标题的样本。") from exc
        if not cursor.rowcount:
            raise HTTPException(404, NOT_FOUND)
    return {"id": sample_id}


@router.delete("/samples/{sample_id}")
def delete(sample_id: int):
    with closing(connect(DB)) as db, db:
        if not db.execute("DELETE FROM viral_samples WHERE id=?", (sample_id,)).rowcount:
            raise HTTPException(404, NOT_FOUND)
    return {"id": sample_id}


@router.get("/playbooks")
def playbooks():
    result = dict.fromkeys(get_args(SkillPlatform))
    with closing(connect(DB)) as db:
        for row in db.execute("SELECT * FROM platform_skills"):
            result[row["platform"]] = {
                **dict(row),
                **{field: json.loads(row[field]) for field in JSON_FIELDS},
            }
    return {"playbooks": result}


@router.put("/playbooks/{platform}")
def update(platform: SkillPlatform, rules: Playbook):
    with closing(connect(DB)) as db, db:
        return save_playbook(db, platform, rules)


class LearnOptions(StrictModel):
    platform: SkillPlatform
    limit: int = Field(default=50, ge=5, le=100)


@router.post("/learn")
def distill(options: LearnOptions):
    with closing(connect(DB)) as db:
        selected, digest = training_set(db, options.platform, options.limit)
        if len(selected) < 5:
            raise HTTPException(422, "请为当前平台收录至少 5 条样本后再学习。")
        try:
            rules = learn(options.platform, selected)
        except OpenAIError as exc:
            raise HTTPException(502, "学习请求失败，请检查本机模型配置及网络。") from exc
        with db:
            return save_playbook(db, options.platform, rules, len(selected), digest)
