"""本地逐字审稿，保留原稿中的空白和位置，替换建议只生成一次。"""

import re
from typing import Literal, Self

from pydantic import Field, model_validator

from .models import StrictModel


class SensitiveWord(StrictModel):
    category: Literal["极限广告词", "平台引流限流词", "高风险违规词"]
    word: str = Field(min_length=1, pattern=r"^[^\r\n]+$")
    replacement: str = Field(default="", pattern=r"^[^\r\n]*$")


class SensitiveWords(StrictModel):
    words: list[SensitiveWord]

    @model_validator(mode="after")
    def distinct_words(self) -> Self:
        seen = set()
        for rule in self.words:
            key = rule.word.lower()
            if key in seen:
                raise ValueError(f"「{rule.word}」重复出现，请只保留一条规则")
            if key == rule.replacement.lower():
                raise ValueError(f"「{rule.word}」的推荐替换与原词相同，仅提示请留空")
            seen.add(key)
        return self

    def scan(self, fields: dict[str, str]) -> dict:
        hits, patch = [], {}
        rules = {rule.word.lower(): rule for rule in self.words}
        if rules:
            # 同一位置先取最长词，例如「加微信」不重复计入「微信」。
            terms = sorted((rule.word for rule in self.words), key=len, reverse=True)
            pattern = re.compile("|".join(map(re.escape, terms)), re.IGNORECASE | re.ASCII)
            for field, text in fields.items():
                cursor = 0
                parts = []
                for match in pattern.finditer(text):
                    rule = rules[match[0].lower()]
                    hits.append(
                        {
                            "field": field,
                            "start": match.start(),
                            "end": match.end(),
                            "word": match[0],
                            "category": rule.category,
                            "replacement": rule.replacement,
                        }
                    )
                    if rule.replacement:
                        parts.extend((text[cursor : match.start()], rule.replacement))
                        cursor = match.end()
                if parts:
                    patch[field] = "".join(parts) + text[cursor:]
        return {"size": len(rules), "hits": hits, "patch": patch}
