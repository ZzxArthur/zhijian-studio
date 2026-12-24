"""手选创作题材。与随机抽取的语料分库存放，删改选题不会影响已存档的稿件。"""

import csv
import re
import sqlite3
from contextlib import closing
from itertools import zip_longest
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, TypeAdapter

from .models import StrictModel, Style

DB = Path("data/ideas.db")
DEFAULTS = Path(__file__).with_name("defaults")
Kind = Literal["discussion", "philosophy", "rebuttal", "story"]
KIND_LABELS = {
    "discussion": "讨论话题",
    "philosophy": "哲理短句",
    "rebuttal": "观点交锋",
    "story": "虚构故事",
}


class IdeaInput(StrictModel):
    kind: Kind
    title: str = Field(min_length=1, max_length=40, pattern=r"^[^\r\n]+$")
    summary: str = Field(min_length=1, max_length=300)
    question: str = Field(min_length=1, max_length=60, pattern=r"^[^\r\n]+$")
    tags: list[Annotated[str, StringConstraints(pattern=r"^[^#\s,，]{1,24}$")]] = Field(
        default_factory=list, max_length=8
    )
    style: Style
    favorite: bool = False


class Idea(IdeaInput):
    id: int


INSERT = """INSERT INTO ideas(kind,title,summary,question,tags,style,favorite)
            VALUES(:kind,:title,:summary,:question,:tags,:style,:favorite)"""


def values(item: IdeaInput):
    return {**item.model_dump(), "tags": ",".join(item.tags)}


def _key(text: str) -> str:
    return re.sub(r"[\W_]", "", text.casefold())


def append_new(db: sqlite3.Connection, items: list[IdeaInput]) -> int:
    """同一批和旧库都按标题与正文去重，保留用户在原记录上做的修改。"""
    titles, summaries = set(), set()
    for title, summary in db.execute("SELECT title,summary FROM ideas"):
        titles.add(_key(title))
        summaries.add(_key(summary))
    added = 0
    for item in items:
        title, summary = _key(item.title), _key(item.summary)
        if title in titles or summary in summaries:
            continue
        db.execute(INSERT, values(item))
        titles.add(title)
        summaries.add(summary)
        added += 1
    return added


def _library() -> list[IdeaInput]:
    groups = []
    for kind in KIND_LABELS:
        entries = []
        with (DEFAULTS / "library" / f"{kind}.psv").open(encoding="utf-8") as file:
            for title, summary, question, tags, style in csv.reader(file, delimiter="|"):
                entries.append(
                    IdeaInput(
                        kind=kind,
                        title=title,
                        summary=summary,
                        question=question,
                        tags=tags.split(","),
                        style=style,
                    )
                )
        groups.append(entries)
    return [item for row in zip_longest(*groups) for item in row if item]


def init_ideas(seed: bool = True):
    """保留原 36 条的 ID。旧库只追加一次新题包，不恢复用户主动删除的记录。"""
    fresh = not DB.exists()
    DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB)) as db, db:
        if db.execute("PRAGMA user_version").fetchone()[0] >= 1:
            return
        db.execute("BEGIN")
        db.execute("""CREATE TABLE IF NOT EXISTS ideas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL, title TEXT NOT NULL, summary TEXT NOT NULL,
            question TEXT NOT NULL, tags TEXT NOT NULL, style TEXT NOT NULL,
            favorite INTEGER NOT NULL DEFAULT 0
        )""")
        db.execute("""CREATE TABLE idea_growth (
            day TEXT PRIMARY KEY, status TEXT NOT NULL, added INTEGER DEFAULT 0
        )""")
        if fresh and seed:
            items = TypeAdapter(list[IdeaInput]).validate_json(
                (DEFAULTS / "ideas.json").read_bytes()
            )
            db.executemany(INSERT, map(values, items))
        if seed and db.execute("SELECT 1 FROM ideas LIMIT 1").fetchone():
            append_new(db, _library())
        db.execute("PRAGMA user_version = 1")


def read_ideas(idea_id: int | None = None) -> list[Idea]:
    with closing(sqlite3.connect(DB)) as db:
        db.row_factory = sqlite3.Row
        rows = (
            db.execute("SELECT * FROM ideas ORDER BY id")
            if idea_id is None
            else db.execute("SELECT * FROM ideas WHERE id=?", (idea_id,))
        )
        return [from_row(row) for row in rows]


def from_row(row: sqlite3.Row) -> Idea:
    return Idea(
        **{
            **row,
            "tags": row["tags"].split(",") if row["tags"] else [],
            "favorite": bool(row["favorite"]),
        }
    )
