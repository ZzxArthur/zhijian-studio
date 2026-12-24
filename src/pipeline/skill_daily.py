"""定时收录与按需学习。每日任务和编辑室共用样本、模型与写作规则。"""

import sqlite3
from datetime import date, datetime
from typing import Literal, get_args

import httpx
from openai import OpenAIError

from .skill_charts import chart_samples
from .skill_zhihu import zhihu_daily
from .skills import import_samples, learn, save_playbook, training_set
from .storage import TZ, SkillPlatform

DailyMode = Literal["paused", "collect", "changed", "batch"]
PLATFORMS = get_args(SkillPlatform)
# 两类垂直榜交替补充总榜。抖音的垂直公开榜目前缺少有互动量的作品。
SECTIONS = {"xiaohongshu": ("lifestyle", "education"), "wechat": ("education", "ai-tech")}


def daily_status(db: sqlite3.Connection, platform: SkillPlatform) -> dict:
    row = db.execute(
        """SELECT mode,run_at,added,updated,duplicates,message,failed
           FROM skill_daily WHERE platform=?""",
        (platform,),
    ).fetchone()
    return dict(row) if row else {"mode": "collect", "run_at": None}


def _auto_learn(db: sqlite3.Connection, platform: SkillPlatform, day: date) -> str:
    state = db.execute(
        """SELECT d.*, p.learned_at FROM skill_daily d
           LEFT JOIN platform_skills p USING(platform) WHERE d.platform=?""",
        (platform,),
    ).fetchone()
    if state["mode"] not in ("changed", "batch"):
        return "仅收录"
    selected, digest = training_set(db, platform, 50)
    if len(selected) < 5:
        return f"还需 {5 - len(selected)} 条样本才能学习"
    today = day.isoformat()
    if state["attempt_day"] == today or (state["learned_at"] or "").startswith(today):
        return "今天已执行过学习"
    if state["learned_digest"] == digest:
        return "入选样本未变，沿用现有规则"
    if state["mode"] == "batch" and state["learned_at"]:
        new_count = db.execute(
            "SELECT COUNT(*) FROM viral_samples WHERE platform=? AND created_at>?",
            (platform, state["learned_at"]),
        ).fetchone()[0]
        if new_count < 5:
            return f"已累计 {new_count} 条，满 5 条再学习"

    # 模型请求前先记下日期，关机补跑或接口异常都不会在当天重复发起学习。
    with db:
        db.execute("UPDATE skill_daily SET attempt_day=? WHERE platform=?", (today, platform))
    rules = learn(platform, selected)
    with db:
        save_playbook(db, platform, rules, len(selected), digest)
    return f"已从 {len(selected)} 条样本学习"


def run_daily(
    db: sqlite3.Connection,
    client: httpx.Client,
    platform: SkillPlatform,
    day: date,
    collect_only: bool = False,
) -> dict | None:
    """每个平台单独提交，模型出错时样本已入库，原有规则不受影响。"""
    with db:
        db.execute("INSERT OR IGNORE INTO skill_daily(platform) VALUES (?)", (platform,))
    if daily_status(db, platform)["mode"] == "paused":
        return None
    counts = {"added": 0, "updated": 0, "duplicates": 0}
    failed = False
    warning = ""
    try:
        if platform == "zhihu":
            count = db.execute(
                "SELECT count(*) FROM viral_samples WHERE platform='zhihu'"
            ).fetchone()[0]
            samples = zhihu_daily(client, day, bootstrap=count < 5)
        else:
            samples = chart_samples(client, platform)
            if platform in SECTIONS:
                section = SECTIONS[platform][day.toordinal() % 2]
                try:
                    samples.extend(chart_samples(client, platform, section))
                except (httpx.HTTPError, ValueError):
                    warning = "分类榜暂不可用，已取总榜。"
            samples = [s for s in samples if s.likes >= 100]
    except (httpx.HTTPError, ValueError) as exc:
        failed = True
        message = f"采集失败（{type(exc).__name__}），请检查网络和榜单是否可用"
    else:
        with db:
            counts = import_samples(db, samples)
        try:
            message = "仅收录" if collect_only else _auto_learn(db, platform, day)
        except (OpenAIError, RuntimeError, ValueError) as exc:
            failed = True
            message = f"学习失败（{type(exc).__name__}），已保留样本和原规则"
    with db:
        db.execute(
            """UPDATE skill_daily SET run_at=:at,added=:added,updated=:updated,
               duplicates=:duplicates,message=:message,failed=:failed WHERE platform=:platform""",
            dict(
                counts,
                at=datetime.now(TZ).isoformat(),
                message=warning + message,
                failed=failed,
                platform=platform,
            ),
        )
    return daily_status(db, platform)
