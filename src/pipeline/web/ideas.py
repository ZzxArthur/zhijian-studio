"""本地选题与收藏。"""

import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from ..growth import enabled
from ..ideas import DB, INSERT, KIND_LABELS, Idea, IdeaInput, Kind, from_row, read_ideas, values
from ..storage import TZ

router = APIRouter(prefix="/api/ideas", tags=["选题库"])


@router.get("")
def ideas() -> list[Idea]:
    return read_ideas()


@router.post("", status_code=201)
def add(item: IdeaInput) -> Idea:
    with closing(sqlite3.connect(DB)) as db, db:
        key = db.execute(INSERT, values(item)).lastrowid
    return Idea(id=key, **item.model_dump())


@router.put("/{idea_id}")
def update(idea_id: int, item: IdeaInput) -> Idea:
    with closing(sqlite3.connect(DB)) as db, db:
        changed = db.execute(
            """UPDATE ideas SET kind=:kind, title=:title, summary=:summary,
            question=:question, tags=:tags, style=:style, favorite=:favorite WHERE id=:id""",
            {**values(item), "id": idea_id},
        )
        if not changed.rowcount:
            raise HTTPException(404, "选题已删除，请刷新选题库。")
    return Idea(id=idea_id, **item.model_dump())


@router.delete("/{idea_id}", status_code=204)
def remove(idea_id: int):
    with closing(sqlite3.connect(DB)) as db, db:
        if not db.execute("DELETE FROM ideas WHERE id=?", (idea_id,)).rowcount:
            raise HTTPException(404, "选题已删除，请刷新选题库。")


@router.get("/browse")
def browse(
    scope: Kind | Literal["all", "daily", "favorite"] = "daily",
    q: str = Query("", max_length=100),
    tag: str = Query("", max_length=24),
    page: int = Query(1, ge=1),
    surprise: bool = False,
):
    day = datetime.now(TZ).date()
    with closing(sqlite3.connect(DB)) as db:
        db.row_factory = sqlite3.Row
        counts = dict.fromkeys(KIND_LABELS, 0)
        today = []
        tags = Counter()
        favorites = 0
        # 以固定顺序打散同一主题的相邻编号。每类每天前进两格，不依赖常驻进程。
        groups = {kind: [] for kind in KIND_LABELS}
        for row in db.execute("""SELECT id,kind,favorite,tags FROM ideas
                               ORDER BY (id * 2654435761) % 4294967296"""):
            groups[row["kind"]].append(row["id"])
            favorites += row["favorite"]
            if row["tags"]:
                tags.update(row["tags"].split(","))
        for kind, ids in groups.items():
            counts[kind] = len(ids)
            today.extend(ids[(day.toordinal() * 2 + n) % len(ids)] for n in range(min(2, len(ids))))
        counts.update(all=sum(counts.values()), daily=len(today), favorite=favorites)
        params = []
        filters = []
        order = "id DESC"
        if scope == "daily":
            filters.append("id IN (" + ",".join("?" for _ in today) + ")")
            params.extend(today)
            arranged = ",".join(map(str, today[::2] + today[1::2]))
            order = f"instr(',{arranged},', ',' || id || ',')"
        elif scope == "favorite":
            filters.append("favorite=1")
        elif scope != "all":
            filters.append("kind=?")
            params.append(scope)
        if tag:
            filters.append("instr(','||tags||',', ','||?||',')>0")
            params.append(tag)
        if keyword := q.strip().casefold():
            if keyword.startswith("#") and keyword[1:].isdecimal():
                filters.append("id=?")
                params.append(keyword[1:])
            else:
                filters.append("instr(lower(title||' '||summary||' '||question||' '||tags),?)>0")
                params.append(keyword.removeprefix("#"))
        where = " WHERE " + " AND ".join(filters) if filters else ""
        total = db.execute("SELECT count(*) FROM ideas" + where, params).fetchone()[0]
        page = min(page, max(1, (total + 7) // 8))
        order = "random()" if surprise else order
        rows = db.execute(
            f"SELECT * FROM ideas{where} ORDER BY {order} LIMIT ? OFFSET ?",
            [*params, 1 if surprise else 8, 0 if surprise else (page - 1) * 8],
        )
        growth = db.execute(
            "SELECT day,status,added FROM idea_growth WHERE day=?", (day.isoformat(),)
        ).fetchone()
        return {
            "items": [from_row(row) for row in rows],
            "page": page,
            "total": total,
            "counts": counts,
            "tags": [tag for tag, _ in tags.most_common()],
            "day": day.isoformat(),
            "auto": enabled(),
            "growth": dict(growth) if growth else None,
        }
