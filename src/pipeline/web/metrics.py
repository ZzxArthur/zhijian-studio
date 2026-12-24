"""本地发布登记与复盘。空的指标没有观测值，不能当成零。"""

from collections import defaultdict
from contextlib import closing
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field, field_validator

from ..cli import DB
from ..models import StrictModel
from ..storage import TZ, connect

router = APIRouter(prefix="/api/metrics", tags=["发布与复盘"])
Platform = Literal["xiaohongshu", "wechat"]
Count = Annotated[int, Field(ge=0, le=2**53 - 1)]
COUNTERS = ("views", "likes", "collects", "comments", "follows")
WECHAT_ONLY = ("wows", "shares")
MISSING = "这个平台还没有复盘记录。"


class MetricInput(StrictModel):
    status: Literal["draft", "published"] = "draft"
    published_at: str | None = None
    views: Count | None = None
    likes: Count | None = None
    collects: Count | None = None
    comments: Count | None = None
    follows: Count | None = None
    wows: Count | None = None
    shares: Count | None = None
    notes: str = ""

    @field_validator("published_at")
    @classmethod
    def local_time(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=TZ)
        return stamp.astimezone(TZ).isoformat()


class Metric(MetricInput):
    issue_id: str
    platform: Platform
    published_style: str | None
    updated_at: str


def all_metrics(issue_id: str | None = None) -> dict[str, dict[str, Metric]]:
    result: dict[str, dict[str, Metric]] = {}
    with closing(connect(DB)) as db:
        query = "SELECT * FROM publish_metrics"
        rows = (
            db.execute(query)
            if issue_id is None
            else db.execute(query + " WHERE issue_id=?", (issue_id,))
        )
        for row in rows:
            metric = Metric.model_construct(**dict(row))
            result.setdefault(metric.issue_id, {})[metric.platform] = metric
    return result


def _average(records: list[Metric], platform: Platform) -> dict:
    averages = {}
    samples = {}
    fields = COUNTERS + WECHAT_ONLY if platform == "wechat" else COUNTERS
    for key in fields:
        values = [value for record in records if (value := getattr(record, key)) is not None]
        samples[key] = len(values)
        averages[key] = sum(values) / len(values) if values else None
    return {"count": len(records), "samples": samples, "averages": averages}


@router.get("/stats")
def stats(platform: Platform = "xiaohongshu"):
    # 归档本身也需要 all_metrics，在处理请求时再引入其目录读取逻辑。
    from .archive import issues

    items = []
    by_mode = defaultdict(list)
    by_style = defaultdict(list)
    for issue in issues():
        metric = issue["metrics"].get(platform)
        if not metric or metric.status != "published":
            continue
        by_mode[issue["mode"]].append(metric)
        by_style[metric.published_style].append(metric)
        items.append(
            {
                "id": issue["id"],
                "day": issue["day"],
                "topic": issue["topic"],
                "mode": issue["mode"],
                "style": metric.published_style,
                "metric": metric,
            }
        )
    items.sort(key=lambda item: item["metric"].published_at, reverse=True)
    return {
        "platform": platform,
        "total": len(items),
        "overall": _average([item["metric"] for item in items], platform),
        "by_mode": {key: _average(group, platform) for key, group in by_mode.items()},
        "by_style": {key: _average(group, platform) for key, group in by_style.items()},
        "items": items,
    }


@router.get("/{issue_id}")
def issue_metrics(issue_id: str) -> dict[str, Metric]:
    from .archive import issue_folder

    issue_folder(issue_id)
    return all_metrics(issue_id).get(issue_id, {})


@router.get("/{issue_id}/{platform}")
def get_metric(issue_id: str, platform: Platform) -> Metric:
    metric = issue_metrics(issue_id).get(platform)
    if not metric:
        raise HTTPException(404, MISSING)
    return metric


@router.put("/{issue_id}/{platform}")
def save_metric(issue_id: str, platform: Platform, data: MetricInput) -> Metric:
    from .archive import issue_folder, read_issue, wechat_assets

    folder = issue_folder(issue_id)
    if platform != "wechat" and (data.wows is not None or data.shares is not None):
        raise HTTPException(422, "在看和转发只用于公众号复盘。")
    now = datetime.now(TZ).isoformat()
    with closing(connect(DB)) as db, db:
        previous = db.execute(
            "SELECT * FROM publish_metrics WHERE issue_id=? AND platform=?",
            (issue_id, platform),
        ).fetchone()
        # 只改提交的字段，旧版客户端不会清掉新指标，显式的 null 则清空单项。
        values = dict(previous) if previous else {}
        values.update(data.model_dump(exclude_unset=previous is not None))
        values.update(issue_id=issue_id, platform=platform, updated_at=now)
        if values["status"] == "published":
            values["published_at"] = (
                data.published_at or (previous and previous["published_at"]) or now
            )
            # 重绘归档不会改变当时实际发布的模板，回到草稿后可重新登记。
            if not values.get("published_style"):
                covers = wechat_assets(folder) if platform == "wechat" else None
                values["published_style"] = (
                    covers["style"] if covers else read_issue(folder)[1]["style"]
                )
        else:
            values.update(published_at=None, published_style=None)
        db.execute(
            """INSERT OR REPLACE INTO publish_metrics
               (issue_id,platform,status,published_at,published_style,
                views,likes,collects,comments,follows,wows,shares,notes,updated_at)
               VALUES (:issue_id,:platform,:status,:published_at,:published_style,
                       :views,:likes,:collects,:comments,:follows,:wows,:shares,:notes,:updated_at)""",
            values,
        )
    return Metric.model_construct(**values)


@router.post("/{issue_id}/xiaohongshu/publish")
def mark_xhs_published(issue_id: str) -> Metric:
    """只登记用户确认的发布状态，不会调用小红书或覆盖已有复盘。"""
    return save_metric(issue_id, "xiaohongshu", MetricInput(status="published"))


@router.delete("/{issue_id}/{platform}", status_code=204)
def delete_metric(issue_id: str, platform: Platform):
    from .archive import issue_folder

    issue_folder(issue_id)
    with closing(connect(DB)) as db, db:
        deleted = db.execute(
            "DELETE FROM publish_metrics WHERE issue_id=? AND platform=?", (issue_id, platform)
        )
        if not deleted.rowcount:
            raise HTTPException(404, MISSING)
