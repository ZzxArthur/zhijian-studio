"""对标爆款范例库（Few-Shot），为模型提供真实高互动网感参照。"""

import json
from contextlib import closing
from heapq import nlargest
from pathlib import Path

import yaml
from pydantic import ConfigDict, Field

from .models import DraftMode, StrictModel, TargetPlatform, Text
from .storage import DB, connect, relevance


class BenchmarkItem(StrictModel):
    model_config = ConfigDict(extra="forbid")
    title: Text
    modes: list[DraftMode] = Field(min_length=1)
    quote: str = Field(default="", max_length=60)
    excerpt: str = Field(min_length=1, max_length=500)
    why_it_works: str = Field(min_length=1, max_length=200)
    tags: list[str] = Field(default_factory=list)


class Benchmarks(StrictModel):
    model_config = ConfigDict(extra="forbid")
    items: list[BenchmarkItem] = Field(default_factory=list)

    def pick(self, mode: DraftMode, limit: int = 3) -> list[dict]:
        """优先挑选匹配当前模式的范例，返回精简后的 few-shot 字典。"""
        matched = [item for item in self.items if mode in item.modes]
        chosen = matched[:limit]
        return [
            {
                "标题": item.title,
                **({"大字句": item.quote} if item.quote else {}),
                "正文节选": item.excerpt,
                "爆点拆解": item.why_it_works,
            }
            for item in chosen
        ]


def load_benchmarks(path: Path = Path("config/benchmarks.yaml")) -> Benchmarks:
    if not path.is_file():
        return Benchmarks()
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Benchmarks.model_validate(raw or {"items": []})


def learned_style(
    target: TargetPlatform, topic: str | None = None, hints: list[str] | None = None
) -> tuple[str, dict]:
    """初稿按主投平台选真实范例。润色时只读指令，不再传样本。"""
    if target == "toutiao" or not DB.is_file():
        return "", {}
    platform = "xiaohongshu" if target in ("auto", "xhs_cards", "xhs_spark") else target
    with closing(connect(DB)) as db:
        skill = db.execute(
            "SELECT summary_prompt,title_patterns,content_rules FROM platform_skills WHERE platform=?",
            (platform,),
        ).fetchone()
        if not skill:
            return "", {}
        prompt = (
            f"\n主投平台 {platform} 的写作 Skill，仅用于文风和节奏。"
            "若与事实、字数、禁用话题或输出格式冲突，以原编辑要求为准。\n"
            + skill["summary_prompt"]
            + "\n"
        )
        if topic is None:
            return prompt, {}
        rows = db.execute(
            """SELECT id, title, substr(body,1,240) AS excerpt, tags, likes
               FROM viral_samples WHERE platform=?""",
            (platform,),
        )

        def rank(row):
            text = f"{row['title']} {row['tags']} {row['excerpt']}"
            return (*relevance(text, topic, hints or []), row["likes"], row["id"])

        examples = [
            {"标题": row["title"][:160], "正文节选": row["excerpt"]}
            for row in nlargest(3, rows, key=rank)
        ]
        return prompt, {
            "标题公式参考": json.loads(skill["title_patterns"]),
            "平台写法规则": json.loads(skill["content_rules"]),
            "对标爆款范例": examples,
        }
