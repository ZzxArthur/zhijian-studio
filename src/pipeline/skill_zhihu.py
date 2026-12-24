"""采集知乎日报精选，互动数仅代表日报内的点赞和评论。"""

from datetime import date, timedelta

import httpx
from bs4 import BeautifulSoup

from .skills import Sample

API = "https://daily.zhihu.com/api/4"


def zhihu_daily(client: httpx.Client, day: date, bootstrap: bool) -> list[Sample]:
    """before 接口返回指定日期的前一天；冷启动多取一天。"""
    samples = []
    for offset in range(2 if bootstrap else 1):
        before = day - timedelta(days=offset)
        try:
            response = client.get(f"{API}/news/before/{before:%Y%m%d}")
            stories = response.raise_for_status().json()["stories"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            continue
        if not isinstance(stories, list):
            continue
        for story in stories:
            try:
                if story["type"] != 0 or not story["url"]:
                    continue
                story_id = int(story["id"])
                stats = client.get(f"{API}/story-extra/{story_id}").raise_for_status().json()
                if type(stats["popularity"]) is not int or stats["popularity"] <= 0:
                    continue
                if type(stats["comments"]) is not int:
                    continue
                detail = client.get(f"{API}/news/{story_id}").raise_for_status().json()
                if not isinstance(detail["body"], str):
                    continue
                html = BeautifulSoup(detail["body"], "html.parser")
                body = "\n".join(
                    " ".join(node.get_text().split()) for node in html.select(".answer .content")
                ).strip()
                if body:
                    samples.append(
                        Sample(
                            platform="zhihu",
                            title=story["title"],
                            body=body[:500],
                            source_url=story["url"],
                            likes=stats["popularity"],
                            comments_count=stats["comments"],
                            tags=["知乎日报精选"],
                        )
                    )
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                continue
    if not samples:
        raise ValueError("知乎日报未获取到有点赞和正文的精选文章")
    return samples
