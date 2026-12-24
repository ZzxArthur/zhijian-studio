"""命令行与热点雷达共享 RSS / Atom、DailyHotApi 和 Reddit 采集器。"""

import calendar
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal
from urllib.parse import urljoin

import feedparser
import httpx
import yaml
from bs4 import BeautifulSoup
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, TypeAdapter, ValidationError

from .radar import Platform, RadarInput, RadarPreferences, infer_platform
from .storage import TZ, News

logger = logging.getLogger(__name__)
_DATE = TypeAdapter(datetime)


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["rss", "dailyhot", "reddit"]
    name: str = Field(min_length=1)
    url: HttpUrl
    enabled: bool = True
    platform: Platform | None = None

    @property
    def resolved_platform(self) -> Platform:
        if self.platform:
            return self.platform
        return "reddit" if self.kind == "reddit" else infer_platform(self.name, str(self.url))


class Sources(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_age_days: int = Field(default=3, ge=1)
    limit_per_source: int = Field(default=10, ge=1)
    timeout_seconds: float = Field(default=10, gt=0)
    extract_text: bool = False
    sources: list[Source]


@dataclass
class Entry:
    title: str
    link: str
    summary: str
    published: datetime | None
    content: str = ""
    heat: str = ""


@dataclass
class Report:
    source: Source
    items: list[RadarInput]
    error: str | None = None
    fallback: bool = False


def _plain(value) -> str:
    if not isinstance(value, str):
        return ""
    if "<" in value and ">" in value:
        return BeautifulSoup(value, "html.parser").get_text("\n", strip=True)
    return value.strip()


def _published(stamp) -> datetime | None:
    if not stamp:
        return None
    try:
        parsed = _DATE.validate_python(stamp)
    except ValidationError:
        return None
    return parsed.astimezone(TZ) if parsed.tzinfo else parsed.replace(tzinfo=TZ)


def _rss(response: httpx.Response):
    parsed = feedparser.parse(response.content)
    if not parsed.entries and (parsed.bozo or not parsed.version):
        raise ValueError("未能读取 RSS/Atom")
    for entry in parsed.entries:
        # Atom 的 updated 是最后修改时间，不能代替原始发布日期。
        stamp = entry.get("published_parsed")
        published = datetime.fromtimestamp(calendar.timegm(stamp), TZ) if stamp else None
        content = _plain((entry.get("content") or [{}])[0].get("value", ""))
        summary = _plain(entry.get("summary"))
        yield Entry(
            entry.get("title"), entry.get("link"), summary or content, published, content or summary
        )


def _dailyhot_entries(response: httpx.Response):
    raw = response.json()
    records = raw.get("data") if isinstance(raw, dict) else raw
    if not isinstance(records, list):
        raise TypeError("热榜接口缺少列表或 data 数组")
    for entry in records:
        if not isinstance(entry, dict):
            continue
        content = _plain(entry.get("content") or entry.get("content_rendered"))
        summary = _plain(entry.get("desc") or entry.get("summary")) or content
        heat = next(
            (str(entry[key]) for key in ("hot", "heat", "hotValue") if entry.get(key) is not None),
            "",
        )
        if not heat and entry.get("replies") is not None:
            heat = f"{entry['replies']} 回复"
        # 贴吧热议榜在 JSON 链接中仍使用 HTML 转义的查询参数分隔符。
        link = entry.get("url") or entry.get("mobileUrl")
        yield Entry(
            entry.get("title"),
            link.replace("&amp;", "&") if isinstance(link, str) else link,
            summary,
            _published(entry.get("timestamp") or entry.get("created") or entry.get("published_at")),
            content or summary,
            heat,
        )


def _dailyhot(response: httpx.Response):
    """保留原有四字段迭代接口。"""
    for entry in _dailyhot_entries(response):
        yield entry.title, entry.link, entry.summary, entry.published


def _reddit(response: httpx.Response):
    raw = response.json()
    data = raw.get("data") if isinstance(raw, dict) else None
    if not isinstance(data, dict) or not isinstance(data.get("children"), list):
        raise TypeError("Reddit 接口缺少 data.children")
    for child in data["children"]:
        post = child.get("data") if isinstance(child, dict) else None
        if not isinstance(post, dict):
            continue
        text = post.get("selftext") or ""
        if text in ("[deleted]", "[removed]"):
            continue
        score = post.get("score")
        yield Entry(
            post.get("title"),
            post.get("permalink") or post.get("url"),
            text,
            _published(post.get("created_utc")),
            text,
            str(score) if score is not None else "",
        )


def _reason(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code}"
    if isinstance(exc, httpx.TimeoutException):
        return "请求超时"
    if isinstance(exc, httpx.RequestError):
        return f"连接失败（{type(exc).__name__}）"
    if isinstance(exc, (TypeError, ValueError)) and str(exc):
        return str(exc).partition("\n")[0][:120]
    return f"解析失败（{type(exc).__name__}）"


def _fetch(
    client: httpx.Client, config: Sources, source: Source, preferences: RadarPreferences | None
) -> Report:
    cutoff = datetime.now(TZ) - timedelta(days=config.max_age_days)
    url = httpx.URL(str(source.url))
    result = Report(source, [])
    first_error = ""
    headers = {}
    if source.resolved_platform == "reddit":
        headers["User-Agent"] = (
            os.getenv("REDDIT_USER_AGENT") or "desktop:zhijian.studio.radar:v1.0"
        )
    try:
        if source.kind == "reddit":
            try:
                response = client.get(url, headers=headers).raise_for_status()
                entries = list(_reddit(response))
            except (httpx.HTTPError, TypeError, ValueError) as exc:
                first_error = f"JSON {_reason(exc)}，RSS "
                result.fallback = True
                rss = url.copy_with(path=url.path.removesuffix(".json") + ".rss")
                response = client.get(rss, headers=headers).raise_for_status()
                entries = list(_rss(response))
        else:
            response = client.get(url, headers=headers).raise_for_status()
            parser = _rss if source.kind == "rss" else _dailyhot_entries
            entries = list(parser(response))

        # 在来源条数上限之前排序，只使用已返回的文字，不额外请求全文。
        if preferences:
            entries.sort(
                key=lambda e: preferences.match(f"{e.title}\n{e.summary}\n{e.content}")[0],
                reverse=True,
            )
        for entry in entries:
            if not entry.title or not isinstance(entry.link, str) or not entry.link.strip():
                continue
            if entry.published and entry.published < cutoff:
                continue
            try:
                item = RadarInput(
                    platform=source.resolved_platform,
                    source_name=source.name,
                    title=entry.title,
                    url=urljoin(str(response.url), entry.link.strip()),
                    summary=entry.summary[:800],
                    content=entry.content,
                    heat=entry.heat,
                    published_at=entry.published,
                )
            except ValueError:
                logger.warning("%s 已跳过标题或链接无效的条目", source.name)
                continue
            if config.extract_text and source.kind != "reddit":
                try:
                    page = client.get(str(item.url)).raise_for_status()
                    doc = BeautifulSoup(page.content, "html.parser")
                    paragraphs = (doc.select_one("article,main") or doc).select("p")
                    text = "\n".join(p.get_text(" ", strip=True) for p in paragraphs)
                    if len(text) > len(item.content):
                        item.content = text
                        item.summary = text[:2400]
                except httpx.HTTPError:
                    logger.warning("%s 网页读取失败，保留原摘要", source.name)
            result.items.append(item)
            if len(result.items) >= config.limit_per_source:
                break
    except Exception as exc:  # noqa: BLE001 - 单源边界：第三方源的异常不影响其他源与命令行出稿。
        result.error = first_error + _reason(exc)
        logger.warning("%s 采集异常，继续其他来源 (%s)", source.name, result.error)
    return result


def collect_reports(
    config: Sources,
    source_names: list[str] | None = None,
    preferences: RadarPreferences | None = None,
) -> list[Report]:
    selected = [
        s for s in config.sources if (s.enabled if source_names is None else s.name in source_names)
    ]
    with (
        httpx.Client(
            timeout=config.timeout_seconds,
            follow_redirects=True,
            headers={"User-Agent": "ContentPipeline/1.0"},
        ) as client,
        ThreadPoolExecutor(max_workers=4) as pool,
    ):
        return list(pool.map(lambda source: _fetch(client, config, source, preferences), selected))


def collect(path: Path) -> list[News]:
    config = Sources.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    return [
        News.model_construct(
            title=item.title,
            url=str(item.url),
            source=item.source_name,
            summary=item.summary,
            published_at=item.published_at.isoformat() if item.published_at else "",
        )
        for report in collect_reports(config)
        for item in report.items
    ]
