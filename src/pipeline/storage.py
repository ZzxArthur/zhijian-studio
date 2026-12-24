"""个人语料、新闻历史和选材规则。时间统一记录为上海时间。"""

import csv
import hashlib
import json
import re
import sqlite3
import unicodedata
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from typing import Literal, get_args
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, TypeAdapter, field_validator

TZ = ZoneInfo("Asia/Shanghai")
DB = Path("data/vault.db")
Category = Literal["funny", "philosophy", "nostalgia", "quote"]
CATEGORIES = get_args(Category)
SkillPlatform = Literal["xiaohongshu", "douyin", "wechat", "zhihu"]
RadarPlatform = Literal[
    "xiaohongshu",
    "zhihu",
    "wechat",
    "weibo",
    "douyin",
    "baidu",
    "toutiao",
    "tieba",
    "douban",
    "bilibili",
    "v2ex",
    "reddit",
    "other",
]
_HTTP_URL = TypeAdapter(HttpUrl)


class VaultInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, coerce_numbers_to_str=True)

    category: Category
    title: str = Field(min_length=1)
    content: str = Field(min_length=1)
    source: str = ""
    era_or_year: str = ""
    tags: list[str] = Field(default_factory=list)
    mood: str = ""

    @property
    def fingerprint(self) -> str:
        return _fingerprint(self.content)

    @field_validator("tags", mode="before")
    @classmethod
    def read_tags(cls, value):
        if isinstance(value, str):
            return [tag.strip() for tag in re.split(r"[,，|]", value) if tag.strip()]
        return value


class VaultItem(VaultInput):
    id: int
    used_count: int
    last_used_at: str | None
    created_at: str


class News(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1)
    url: str
    source: str = Field(min_length=1)
    summary: str = ""
    published_at: str = ""

    @field_validator("url")
    @classmethod
    def http_link(cls, value: str) -> str:
        return str(_HTTP_URL.validate_python(value))

    @property
    def keys(self) -> tuple[str, str]:
        title = re.sub(r"\W", "", self.title) or self.title
        return canonical_url(self.url), _fingerprint(title)


def canonical_url(value: str) -> str:
    """只用于去重。保留原始链接供用户打开。"""
    url = urlsplit(value)
    query = sorted(
        (k, v)
        for k, v in parse_qsl(url.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in {"spm", "gclid", "fbclid"}
    )
    return urlunsplit(("", url.netloc, url.path.rstrip("/"), urlencode(query), ""))


def _fingerprint(text: str) -> str:
    value = "".join(unicodedata.normalize("NFKC", text).casefold().split())
    return hashlib.sha256(value.encode()).hexdigest()


def _ensure_radar_items(db: sqlite3.Connection) -> None:
    platforms = get_args(RadarPlatform)
    create = f"""CREATE TABLE IF NOT EXISTS radar_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        platform TEXT NOT NULL CHECK (platform IN {platforms}),
        source_name TEXT NOT NULL, title TEXT NOT NULL, url TEXT UNIQUE, dedup_key TEXT UNIQUE,
        summary TEXT NOT NULL DEFAULT '', content TEXT NOT NULL DEFAULT '',
        top_comments TEXT NOT NULL DEFAULT '[]', heat TEXT NOT NULL DEFAULT '',
        published_at TEXT, collected_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new','used','ignored'))
    )"""
    schema = db.execute("SELECT sql FROM sqlite_master WHERE name='radar_items'").fetchone()
    if not schema:
        db.execute(create)
    elif any(f"'{platform}'" not in schema["sql"] for platform in platforms):
        # SQLite 需重建表才能扩展 CHECK。保留历史稿件关联的编号，已删除的编号也不复用。
        with db:
            db.execute("BEGIN")
            db.execute("ALTER TABLE radar_items RENAME TO radar_items_old")
            db.execute(create)
            db.execute("INSERT INTO radar_items SELECT * FROM radar_items_old")
            db.execute("""UPDATE sqlite_sequence SET seq=(
                SELECT MAX(seq) FROM sqlite_sequence WHERE name IN ('radar_items','radar_items_old')
            ) WHERE name='radar_items'""")
            db.execute("DROP TABLE radar_items_old")


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript(f"""
        CREATE TABLE IF NOT EXISTS vault (
            id INTEGER PRIMARY KEY,
            category TEXT NOT NULL CHECK (category IN ('funny','philosophy','nostalgia','quote')),
            title TEXT NOT NULL, content TEXT NOT NULL, source TEXT NOT NULL,
            era_or_year TEXT NOT NULL, tags TEXT NOT NULL, mood TEXT NOT NULL,
            used_count INTEGER NOT NULL DEFAULT 0, last_used_at TEXT, created_at TEXT NOT NULL,
            fingerprint TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS news_history (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL, url TEXT NOT NULL, source TEXT NOT NULL,
            summary TEXT NOT NULL, published_at TEXT NOT NULL,
            first_seen_at TEXT NOT NULL, reported_at TEXT,
            canonical_url TEXT NOT NULL UNIQUE, title_fingerprint TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS radar_fetches (
            name TEXT PRIMARY KEY, last_fetch_at TEXT NOT NULL,
            count INTEGER NOT NULL, added INTEGER NOT NULL, error TEXT, fallback INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS radar_schedule (
            id INTEGER PRIMARY KEY CHECK (id = 1), source_names TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS viral_samples (
            id INTEGER PRIMARY KEY,
            platform TEXT NOT NULL CHECK (platform IN {get_args(SkillPlatform)}),
            title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '',
            likes INTEGER NOT NULL DEFAULT 0, comments_count INTEGER NOT NULL DEFAULT 0,
            tags TEXT NOT NULL DEFAULT '[]', source_url TEXT UNIQUE, source_key TEXT UNIQUE,
            created_at TEXT NOT NULL, UNIQUE(platform,title)
        );
        CREATE INDEX IF NOT EXISTS viral_samples_ranking
            ON viral_samples(platform,likes DESC,created_at DESC,id DESC);
        CREATE TABLE IF NOT EXISTS platform_skills (
            platform TEXT PRIMARY KEY CHECK (platform IN {get_args(SkillPlatform)}),
            sample_count INTEGER NOT NULL, title_patterns TEXT NOT NULL, content_rules TEXT NOT NULL,
            preferred_keywords TEXT NOT NULL, avoid_keywords TEXT NOT NULL,
            summary_prompt TEXT NOT NULL, updated_at TEXT NOT NULL, learned_at TEXT
        );
        CREATE TABLE IF NOT EXISTS skill_daily (
            platform TEXT PRIMARY KEY CHECK (platform IN {get_args(SkillPlatform)}),
            mode TEXT NOT NULL DEFAULT 'collect',
            run_at TEXT, added INTEGER DEFAULT 0, updated INTEGER DEFAULT 0,
            duplicates INTEGER DEFAULT 0, message TEXT DEFAULT '', failed INTEGER DEFAULT 0,
            learned_digest TEXT, attempt_day TEXT
        );
        CREATE TABLE IF NOT EXISTS spark_rotation (
            id INTEGER PRIMARY KEY CHECK (id = 1), generated INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS publish_metrics (
            issue_id TEXT NOT NULL,
            platform TEXT NOT NULL CHECK (platform IN ('xiaohongshu','wechat')),
            status TEXT NOT NULL CHECK (status IN ('draft','published')),
            published_at TEXT, published_style TEXT,
            views INTEGER, likes INTEGER, collects INTEGER, comments INTEGER, follows INTEGER,
            wows INTEGER, shares INTEGER,
            notes TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL,
            PRIMARY KEY (issue_id, platform)
        );
    """)
    _ensure_radar_items(db)
    # 原有复盘保留，新指标默认未录入，避免把旧稿算成 0 次在看或转发。
    columns = {row["name"] for row in db.execute("PRAGMA table_info(publish_metrics)")}
    for name in ("wows", "shares"):
        if name not in columns:
            db.execute(f"ALTER TABLE publish_metrics ADD COLUMN {name} INTEGER")
    return db


def move_metrics(db: sqlite3.Connection, old_id: str, new_id: str) -> None:
    """当日稿件转为历史版本时，两平台的复盘随原稿一起移动。"""
    with db:
        db.execute("UPDATE publish_metrics SET issue_id=? WHERE issue_id=?", (new_id, old_id))


def _vault_values(item: VaultInput) -> tuple[str, ...]:
    return (
        item.category,
        item.title,
        item.content,
        item.source,
        item.era_or_year,
        json.dumps(item.tags, ensure_ascii=False),
        item.mood,
        item.fingerprint,
    )


def _insert(db: sqlite3.Connection, item: VaultInput) -> int:
    cursor = db.execute(
        """INSERT INTO vault
           (category,title,content,source,era_or_year,tags,mood,fingerprint,created_at)
           VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(fingerprint) DO NOTHING""",
        (*_vault_values(item), datetime.now(TZ).isoformat()),
    )
    return cursor.lastrowid if cursor.rowcount else 0


def add_vault(db: sqlite3.Connection, item: VaultInput) -> int:
    with db:
        return _insert(db, item)


def update_vault(db: sqlite3.Connection, item_id: int, item: VaultInput) -> bool:
    with db:
        cursor = db.execute(
            """UPDATE vault SET category=?,title=?,content=?,source=?,era_or_year=?,
               tags=?,mood=?,fingerprint=? WHERE id=?""",
            (*_vault_values(item), item_id),
        )
        return bool(cursor.rowcount)


def parse_vault(content: bytes, suffix: str) -> list[VaultInput]:
    """命令行导入和工作台预览共享格式解析与整批校验。"""
    text = content.decode("utf-8-sig")
    suffix = suffix.lower()
    if suffix == ".json":
        records = json.loads(text)
        if not isinstance(records, list):
            raise ValueError("JSON 须为语料对象数组")
    elif suffix == ".csv":
        records = list(csv.DictReader(StringIO(text, newline="")))
    elif suffix in {".md", ".markdown"}:
        parts = re.split(r"(?m)^---[ \t]*\r?$", text)
        if parts[0].strip() or len(parts) < 3 or len(parts) % 2 == 0:
            raise ValueError("Markdown 每条语料须以两行 --- 包围 YAML 信息，后接正文")
        records = []
        metadata = TypeAdapter(dict)
        for meta, body in zip(parts[1::2], parts[2::2]):
            data = metadata.validate_python(yaml.safe_load(meta))
            records.append({**data, "content": body.strip()})
    else:
        raise ValueError("语料文件须为 JSON、CSV 或 Markdown")
    return TypeAdapter(list[VaultInput]).validate_python(records)


def insert_vault_items(db: sqlite3.Connection, items: list[VaultInput]) -> int:
    with db:
        return sum(_insert(db, item) != 0 for item in items)


def import_vault(db: sqlite3.Connection, path: Path) -> int:
    return insert_vault_items(db, parse_vault(path.read_bytes(), path.suffix))


def list_vault(db: sqlite3.Connection) -> list[VaultItem]:
    rows = db.execute("""SELECT id,category,title,content,source,era_or_year,tags,mood,
                        used_count,last_used_at,created_at FROM vault ORDER BY id""")
    return [
        VaultItem.model_construct(**{**dict(row), "tags": json.loads(row["tags"])}) for row in rows
    ]


def relevance(text: str, topic: str, interests: list[str]) -> tuple[int, int]:
    """先比指定选题，再比兴趣。完整词组优于分散在文中的双字词。"""
    text = text.casefold()

    def score(phrase: str) -> int:
        phrase = phrase.strip().casefold()
        if not phrase:
            return 0
        if phrase in text:
            return 100
        tokens = set(re.findall(r"(?=([\u3400-\u9fff]{2}))", phrase))
        tokens.update(re.findall(r"[a-z0-9]+", phrase))
        return sum(token in text for token in tokens)

    return score(topic), sum(score(interest) for interest in interests)


def pick_vault(
    db: sqlite3.Connection,
    topic: str,
    interests: list[str],
    banned: list[str],
    cooldown_days: int,
    require_match: bool = False,
    exclude_id: int | None = None,
) -> VaultItem | None:
    cutoff = (datetime.now(TZ) - timedelta(days=cooldown_days)).isoformat()
    candidates = []
    for item in list_vault(db):
        if item.id == exclude_id:
            continue
        text = " ".join(
            [item.title, item.content, item.era_or_year, item.mood, *item.tags]
        ).casefold()
        if any(word.casefold() in text for word in banned if word):
            continue
        last = item.last_used_at or ""
        match, focus = relevance(text, topic, interests)
        if require_match and not match:
            continue
        # 人工选题优先，冷却期内尽量换一条。同等匹配时优先最久未用。
        cooling = last if last > cutoff else ""
        key = (not match, cooling, -match, -focus, last, item.used_count, item.id)
        candidates.append((key, item))
    return min(candidates)[1] if candidates else None


def fresh_news(db: sqlite3.Connection, items: list[News]) -> list[News]:
    """只排除已报道和本轮重复，曾采集但未采用的条目仍可使用。"""
    fresh = {}
    now = datetime.now(TZ).isoformat()
    with db:
        for item in items:
            keys = item.keys
            db.execute(
                """INSERT INTO news_history
                   (title,url,source,summary,published_at,first_seen_at,canonical_url,title_fingerprint)
                   VALUES (?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                (item.title, item.url, item.source, item.summary, item.published_at, now, *keys),
            )
            row = db.execute(
                """SELECT id,reported_at FROM news_history
                   WHERE canonical_url=? OR title_fingerprint=? ORDER BY reported_at DESC LIMIT 1""",
                keys,
            ).fetchone()
            if not row["reported_at"]:
                fresh.setdefault(row["id"], item)
    return list(fresh.values())


def mark_used(db: sqlite3.Connection, news: list[News], vault: VaultItem | None) -> None:
    now = datetime.now(TZ).isoformat()
    with db:
        db.executemany(
            """UPDATE news_history SET reported_at=?
               WHERE canonical_url=? OR title_fingerprint=?""",
            [(now, *n.keys) for n in news],
        )
        if vault:
            db.execute(
                "UPDATE vault SET used_count=used_count+1, last_used_at=? WHERE id=?",
                (now, vault.id),
            )
