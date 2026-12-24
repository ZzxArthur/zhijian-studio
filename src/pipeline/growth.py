"""可选的自动扩库。仅在本机显式启用时请求模型，不读取个人选题内容。"""

import asyncio
import logging
import os
import sqlite3
from collections import Counter
from contextlib import asynccontextmanager, closing, suppress
from datetime import date, datetime, time, timedelta
from pathlib import Path

import yaml
from openai import OpenAIError
from pydantic import Field

from .generation import request_json
from .ideas import DB, KIND_LABELS, IdeaInput, append_new
from .models import Direction, StrictModel
from .storage import TZ


class Batch(StrictModel):
    items: list[IdeaInput] = Field(min_length=8, max_length=8)


def enabled() -> bool:
    return os.getenv("IDEAS_DAILY_AI") == "1"


def grow(day: date):
    """一天至多发起一个批次，重启不会重复计费。"""
    with closing(sqlite3.connect(DB)) as db:
        with db:
            started = db.execute(
                "INSERT OR IGNORE INTO idea_growth(day,status) VALUES(?, 'running')",
                (day.isoformat(),),
            )
        if not started.rowcount:
            return
        instruction = """为中文话题编辑室写8条独立、原创的选题，每种kind两条，返回严格的JSON。
discussion 为生活里的两难选择，summary 交代具体处境；philosophy 标题写有洞察力的哲理短句，配具体例子；
rebuttal 标题写一条待辩的明确主张，配有说服力的反例；story 为有细节和转折的微型虚构故事。
每条标题不超过20字，summary 30~100字，question 是开放、可回答的追问。tags 使用2~3个简短中文词。
结合近期关注与场景灵感进行变化，禁止虚构名人引语与新闻，避开禁用话题。不要设置收藏。符合以下结构："""
        try:
            config = Direction.model_validate(
                yaml.safe_load(Path("config/direction.yaml").read_text("utf-8"))
            )
            prompts = (
                "一次意外的重逢",
                "第一次尝试",
                "两个时代的距离",
                "没人留意的劳动",
                "一张不能退的票",
                "即将消失的老物件",
                "一次好意办坏事",
                "意见相左的两代人",
                "沉默的人先开口",
                "借出和归还",
                "一条不成文的规矩",
                "当效率遇到人情",
                "城里和故乡",
            )
            payload = {
                "日期": day.isoformat(),
                "场景灵感": prompts[day.toordinal() % len(prompts)],
                "近期关注": config.interests,
                "禁用话题": config.banned_topics,
            }
            batch = Batch.model_validate(
                request_json(instruction, payload, Batch.model_json_schema())
            )
            if Counter(i.kind for i in batch.items) != {k: 2 for k in KIND_LABELS}:
                raise ValueError("题材分配不符")
            keep = [
                i
                for i in batch.items
                if not any(
                    w.casefold() in i.model_dump_json().casefold() for w in config.banned_topics
                )
            ]
            for i in keep:
                i.favorite = False
            with db:
                count = append_new(db, keep)
                db.execute(
                    "UPDATE idea_growth SET status='done', added=? WHERE day=?",
                    (count, day.isoformat()),
                )
        except (ValueError, RuntimeError, OpenAIError, OSError, yaml.YAMLError) as exc:
            with db:
                db.execute("UPDATE idea_growth SET status='failed' WHERE day=?", (day.isoformat(),))
            logging.getLogger(__name__).error(
                "今日扩库失败（%s），请检查配置、模型和返回格式。原题库可照常使用。",
                type(exc).__name__,
            )


async def _daily():
    while True:
        await asyncio.to_thread(grow, datetime.now(TZ).date())
        now = datetime.now(TZ)
        tomorrow = datetime.combine(now.date() + timedelta(days=1), time.min, TZ)
        await asyncio.sleep((tomorrow - now).total_seconds())


@asynccontextmanager
async def lifespan(app):
    if not enabled():
        yield
        return
    task = asyncio.create_task(_daily())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
