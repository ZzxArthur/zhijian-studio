"""热点雷达的入库契约。采集、手动录入、浏览器收录使用相同的去重规则。"""

import hashlib
import json
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from .storage import TZ, canonical_url
from .storage import RadarPlatform as Platform

if TYPE_CHECKING:
    from .collectors import Report

Status = Literal["new", "used", "ignored"]


@dataclass
class RadarPreferences:
    preferred: list[str]
    avoid: list[str]

    def match(self, text: str) -> tuple[int, str]:
        """每个词只计一次，避免正文重复堆词改变排名。"""
        text = text.casefold()
        hits = [w for w in self.preferred if w.casefold() in text]
        drops = [w for w in self.avoid if w.casefold() in text]
        score = max(0, min(100, 50 + 25 * (len(hits) - len(drops))))
        labels = ["高契合" if score > 50 else "偏冷门" if score < 50 else "一般契合"]
        if hits:
            labels.append("命中 " + "/".join(hits[:3]))
        if drops:
            labels.append("降权 " + "/".join(drops[:3]))
        return score, " · ".join(labels)


def radar_preferences(db: sqlite3.Connection) -> RadarPreferences | None:
    rows = db.execute(
        "SELECT preferred_keywords, avoid_keywords FROM platform_skills ORDER BY platform"
    ).fetchall()
    if not rows:
        return None
    preferred = {w.casefold(): w for row in rows for w in json.loads(row[0])}
    avoid = {w.casefold(): w for row in rows for w in json.loads(row[1])}
    # 不同平台意见相反的词保持中性，也不放入一键筛选。
    return RadarPreferences(
        [w for key, w in preferred.items() if key not in avoid],
        [w for key, w in avoid.items() if key not in preferred],
    )


def infer_platform(name: str, url: str) -> Platform:
    haystack = f"{name} {url}".casefold()
    for platform, hints in (
        ("xiaohongshu", ("小红书", "xiaohongshu", "xhslink")),
        ("zhihu", ("知乎", "zhihu")),
        ("wechat", ("公众号", "wewe", "weixin", "wechat")),
        ("weibo", ("微博", "weibo")),
        ("douyin", ("抖音", "douyin")),
        ("tieba", ("贴吧", "tieba")),
        ("baidu", ("百度", "baidu")),
        ("toutiao", ("头条", "toutiao")),
        ("douban", ("豆瓣", "douban")),
        ("bilibili", ("b站", "b 站", "哔哩哔哩", "bilibili", "b23.tv")),
        ("v2ex", ("v2ex",)),
        ("reddit", ("reddit", "redd.it")),
    ):
        if any(hint in haystack for hint in hints):
            return platform
    return "other"


class RadarInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, coerce_numbers_to_str=True)
    platform: Platform | None = None
    source_name: str = "手动收录"
    title: str = Field(min_length=1)
    url: HttpUrl | Literal[""] | None = None
    summary: str = ""
    content: str = ""
    top_comments: list[str] = Field(default_factory=list)
    heat: str = ""
    published_at: datetime | None = None

    @field_validator("published_at", mode="before")
    @classmethod
    def empty_date(cls, value):
        return None if value == "" else value

    @field_validator("published_at")
    @classmethod
    def published_in_shanghai(cls, value: datetime | None) -> datetime | None:
        if not value:
            return None
        return value.astimezone(TZ) if value.tzinfo else value.replace(tzinfo=TZ)


def insert_items(db: sqlite3.Connection, items: list[RadarInput]) -> list[int]:
    """返回新插入的编号。列表收录后再打开详情可补全正文和热评，保留已用状态。"""
    ids = []
    now = datetime.now(TZ).isoformat()
    for item in items:
        url = str(item.url or "")
        platform = item.platform or infer_platform(item.source_name, url)
        # 无原文链接的手动稿件用正文指纹区分，禁止将伪地址写入来源信息。
        key = (
            canonical_url(url)
            if url
            else hashlib.sha256(
                f"{platform}\n{item.title}\n{item.content or item.summary}".encode()
            ).hexdigest()
        )
        comments = json.dumps(item.top_comments, ensure_ascii=False)
        published = item.published_at.isoformat() if item.published_at else None
        summary = item.summary or item.content[:300]
        cursor = db.execute(
            """INSERT INTO radar_items
               (platform,source_name,title,url,dedup_key,summary,content,
                top_comments,heat,published_at,collected_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
            (
                platform,
                item.source_name or "手动收录",
                item.title,
                url or None,
                key,
                summary,
                item.content,
                comments,
                item.heat,
                published,
                now,
            ),
        )
        if cursor.rowcount:
            ids.append(cursor.lastrowid)
        elif url:
            db.execute(
                """UPDATE radar_items SET
                   content=CASE WHEN length(content)<length(?) THEN ? ELSE content END,
                   summary=CASE WHEN summary='' THEN ? ELSE summary END,
                   top_comments=CASE WHEN top_comments='[]' THEN ? ELSE top_comments END,
                   heat=COALESCE(NULLIF(?,''),heat), published_at=COALESCE(published_at,?)
                   WHERE dedup_key=?""",
                (item.content, item.content, summary, comments, item.heat, published, key),
            )
    return ids


def daily_source_names(db: sqlite3.Connection) -> list[str] | None:
    """还未勾选时沿用 sources.yaml 的默认项，显式清空则暂停。"""
    row = db.execute("SELECT source_names FROM radar_schedule WHERE id=1").fetchone()
    return json.loads(row[0]) if row else None


def save_reports(
    db: sqlite3.Connection,
    reports: list["Report"],
    include_keywords: Sequence[str] = (),
    exclude_keywords: Sequence[str] = (),
) -> tuple[int, list[RadarInput]]:
    """手动和定时采集共用入库、去重及各来源最近一次采集记录。"""
    includes = [word.casefold() for word in include_keywords if word]
    excludes = [word.casefold() for word in exclude_keywords if word]
    added = 0
    accepted = []
    for report in reports:
        matches = []
        for item in report.items:
            text = "\n".join(
                (item.title, item.summary, item.content, *item.top_comments)
            ).casefold()
            if includes and not any(word in text for word in includes):
                continue
            if not any(word in text for word in excludes):
                matches.append(item)
        ids = insert_items(db, matches)
        accepted.extend(matches)
        added += len(ids)
        db.execute(
            """INSERT OR REPLACE INTO radar_fetches
               (name,last_fetch_at,count,added,error,fallback) VALUES (?,?,?,?,?,?)""",
            (
                report.source.name,
                datetime.now(TZ).isoformat(),
                len(report.items),
                len(ids),
                report.error,
                report.fallback,
            ),
        )
    return added, accepted


def read_item(row: sqlite3.Row) -> dict:
    data = dict(row)
    data.pop("dedup_key")
    data["url"] = data["url"] or ""
    data["top_comments"] = json.loads(data["top_comments"])
    return data


def get_radar_item(db: sqlite3.Connection, item_id: int) -> dict | None:
    row = db.execute("SELECT * FROM radar_items WHERE id=?", (item_id,)).fetchone()
    return read_item(row) if row else None
