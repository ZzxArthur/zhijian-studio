"""墨鱼数据免费预览榜。只采用作品明确标注的点赞量，不用阅读或热度代替。"""

import re
from collections import Counter

import httpx
from bs4 import BeautifulSoup
from pydantic import ValidationError

from .skills import Sample
from .storage import SkillPlatform

CHART_URL = "https://www.moyudata.com/hot/"


def chart_samples(
    client: httpx.Client, platform: SkillPlatform, category: str = ""
) -> list[Sample]:
    url = CHART_URL + platform + (f"/{category}" if category else "")
    response = client.get(url)
    response.raise_for_status()
    page = BeautifulSoup(response.text, "html.parser")
    samples = []
    for article in page.select("article"):
        heading = article.find("h3")
        if not heading or not (title := heading.get_text(strip=True)):
            continue
        metrics = {}
        for span in article.find_all("span"):
            text = span.get_text(strip=True)
            if re.match(r"^(点赞|评论)\s*\d", text):
                metrics[text[:2]] = text
        if "点赞" not in metrics:
            continue
        paragraph = article.find("p")
        summary = paragraph.get_text(strip=True) if paragraph else ""
        try:
            sample = Sample(
                platform=platform,
                title=title,
                body=f"摘要：{summary[:297]}" if summary and summary != title else "",
                likes=metrics["点赞"],
                comments_count=metrics.get("评论", 0),
                tags=["墨鱼数据公开榜"],
            )
        except ValidationError:
            continue
        samples.append(sample)
    if not samples and not category:
        raise ValueError("墨鱼数据总榜未找到标有点赞量的作品")
    # 公众号榜的不同文章常把同一句账号签名当作摘要。
    summaries = Counter(sample.body for sample in samples)
    for sample in samples:
        if summaries[sample.body] > 1:
            sample.body = ""
    return samples
