"""本地热点雷达，管理每日采集来源及手动采集。"""

import json
from contextlib import closing
from typing import Literal, get_args

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field

from ..cli import CONFIG, DB
from ..collectors import Sources, collect_reports
from ..models import StrictModel
from ..radar import (
    Platform,
    RadarInput,
    Status,
    daily_source_names,
    insert_items,
    radar_preferences,
    read_item,
    save_reports,
)
from ..storage import connect
from .config import parse_config, read_config

router = APIRouter(prefix="/api/radar", tags=["热点雷达"])
COMMUNITY = ("v2ex", "douban", "other")
MISSING = "未找到这条热点，请刷新列表。"


class Fetch(StrictModel):
    source_names: list[str] | None = None
    include_keywords: list[str] = Field(default_factory=list)
    exclude_keywords: list[str] = Field(default_factory=list)


class ChangeStatus(StrictModel):
    status: Status


class Schedule(StrictModel):
    source_names: list[str]


def _sources(config: Sources, db) -> list[dict]:
    saved = {row["name"]: row for row in db.execute("SELECT * FROM radar_fetches")}
    result = []
    for source in config.sources:
        state = saved.get(source.name)
        result.append(
            {
                **source.model_dump(mode="json"),
                "platform": source.resolved_platform,
                "ok": not state["error"] if state else None,
                "last_fetch_at": state["last_fetch_at"] if state else None,
                "count": state["count"] if state else 0,
                "added": state["added"] if state else 0,
                "error": state["error"] if state else None,
                "fallback": bool(state and state["fallback"]),
            }
        )
    return result


def _source_config(names: list[str] | None) -> Sources:
    config = parse_config("sources", read_config("sources"))
    missing = set(names or []) - {source.name for source in config.sources}
    if missing:
        raise HTTPException(422, "未配置的数据源：" + "、".join(sorted(missing)))
    return config


@router.put("/schedule")
def schedule(options: Schedule):
    _source_config(options.source_names)
    names = list(dict.fromkeys(options.source_names))
    with closing(connect(DB)) as db, db:
        db.execute(
            "INSERT OR REPLACE INTO radar_schedule (id,source_names) VALUES (1,?)",
            (json.dumps(names, ensure_ascii=False),),
        )
    return {"source_names": names}


@router.post("/fetch")
def fetch(options: Fetch):
    config = _source_config(options.source_names)
    with closing(connect(DB)) as db, db:
        preferences = radar_preferences(db)
        reports = collect_reports(config, options.source_names, preferences)
        added, accepted = save_reports(
            db, reports, options.include_keywords, options.exclude_keywords
        )
        selected = {report.source.name for report in reports}
        sources = [s for s in _sources(config, db) if s["name"] in selected]
    response = {"added": added, "sources": sources}
    if preferences:
        items = []
        for item in accepted:
            score, label = preferences.match(
                "\n".join((item.title, item.summary, item.content, *item.top_comments))
            )
            items.append(
                {
                    "title": item.title,
                    "source_name": item.source_name,
                    "url": str(item.url or ""),
                    "match_score": score,
                    "match_label": label,
                }
            )
        response["items"] = sorted(items, key=lambda item: item["match_score"], reverse=True)
    return response


@router.post("/ingest")
def ingest(data: RadarInput | list[RadarInput]):
    items = data if isinstance(data, list) else [data]
    with closing(connect(DB)) as db, db:
        ids = insert_items(db, items)
    return {"added": len(ids), "duplicates": len(items) - len(ids), "ids": ids}


@router.get("")
def search(
    platform: Platform | Literal["all", "community"] = "all",
    status: Status | Literal["all"] = "all",
    q: str = "",
    sort: Literal["auto", "collected_at", "published_at", "match_score"] = "auto",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    config = (
        parse_config("sources", read_config("sources"))
        if (CONFIG / "sources.yaml").is_file()
        else Sources(sources=[])
    )
    clauses = []
    values = []
    if platform == "community":
        clauses.append("platform IN (?,?,?)")
        values.extend(COMMUNITY)
    elif platform != "all":
        clauses.append("platform=?")
        values.append(platform)
    if status != "all":
        clauses.append("status=?")
        values.append(status)
    if q.strip():
        clauses.append(
            "instr(lower(title||' '||source_name||' '||summary||' '||content||' '||top_comments),lower(?))>0"
        )
        values.append(q.strip())
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with closing(connect(DB)) as db:
        total = db.execute("SELECT COUNT(*) FROM radar_items" + where, values).fetchone()[0]
        preferences = radar_preferences(db)
        order = (
            "published_at DESC, id DESC" if sort == "published_at" else "collected_at DESC, id DESC"
        )
        if preferences and sort in ("auto", "match_score"):
            # 先对全部候选排序再分页，修改 Skill 后旧素材也会即时更新。
            db.create_function("radar_score", 1, lambda text: preferences.match(text)[0])
            order = (
                "radar_score(title||char(10)||summary||char(10)||content||char(10)||top_comments) DESC, "
                + order
            )
        rows = db.execute(
            f"SELECT * FROM radar_items{where} ORDER BY {order} LIMIT ? OFFSET ?",
            (*values, page_size, (page - 1) * page_size),
        )
        items = [read_item(row) for row in rows]
        if preferences:
            for item in items:
                item["match_score"], item["match_label"] = preferences.match(
                    "\n".join(
                        (item["title"], item["summary"], item["content"], *item["top_comments"])
                    )
                )
        counts = dict.fromkeys(get_args(Platform), 0)
        counts.update(
            db.execute(
                "SELECT platform, COUNT(*) FROM radar_items WHERE status='new' GROUP BY platform"
            )
        )
        counts["all"] = sum(counts.values())
        counts["community"] = sum(counts[key] for key in COMMUNITY)
        sources = _sources(config, db)
        daily = daily_source_names(db)
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "counts": counts,
        "sources": sources,
        "daily_source_names": daily,
        "has_skills": preferences is not None,
        "preferred_keywords": preferences.preferred if preferences else [],
        "avoid_keywords": preferences.avoid if preferences else [],
    }


@router.patch("/{item_id}")
def patch(item_id: int, change: ChangeStatus):
    with closing(connect(DB)) as db, db:
        if not db.execute(
            "UPDATE radar_items SET status=? WHERE id=?", (change.status, item_id)
        ).rowcount:
            raise HTTPException(404, MISSING)
    return {"id": item_id, "status": change.status}


@router.delete("/{item_id}")
def delete(item_id: int):
    with closing(connect(DB)) as db, db:
        if not db.execute("DELETE FROM radar_items WHERE id=?", (item_id,)).rowcount:
            raise HTTPException(404, MISSING)
    return {"id": item_id}
