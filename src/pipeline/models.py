"""编辑配置和模型一次返回的整套稿件。"""

import re
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from pydantic.json_schema import SkipJsonSchema

Mode = Literal["hot", "nostalgia", "hybrid"]
DraftMode = Mode | Literal["idea", "spark"]
TargetPlatform = Literal["auto", "xhs_spark", "xhs_cards", "douyin", "zhihu", "wechat", "toutiao"]
Style = Literal[
    "photo_film",
    "photo_polaroid",
    "photo_magazine",
    "photo_mood",
    "photo_split",
    "photo_headline",
    "whale",
    "vinyl",
    "botanical",
    "chess",
    "pop_comic",
    "porcelain",
    "latte",
    "pixel",
    "moonrise",
    "blueprint",
    "postcard",
    "swiss",
    "editorial",
    "retro_paper",
    "playful",
    "cinema",
    "ink",
    "notebook",
    "debate",
    "gazette",
    "coast",
]
# 单图模板不参与旧的多页模板选择、自动排期和公众号头图轮换。
OutputStyle = Style | Literal["viral_quote"]
SparkColor = Literal["#FFFCE0", "#DDFCE0", "#FFE8EE", "#E3F3FF", "#F7F3EA"]
Short = Annotated[str, StringConstraints(min_length=1, max_length=20, pattern=r"^[^\r\n]+$")]
Text = Annotated[str, StringConstraints(min_length=1)]
MODES = ("hot", "nostalgia", "hybrid")


class StrictModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, str_strip_whitespace=True, allow_inf_nan=False
    )


class Direction(StrictModel):
    direction: Text
    interests: list[Text]
    persona: Text
    tone: Text
    banned_topics: list[Text]
    manual_topic: str = Field(default="", max_length=100)
    weights: dict[Mode, Annotated[float, Field(ge=0)]]
    schedule: dict[Annotated[int, Field(ge=1, le=7)], Mode] = Field(default_factory=dict)
    cooldown_days: int = Field(default=7, ge=0)
    style: Style | Literal["auto"] = "auto"
    style_by_mode: dict[Mode, Style]
    brand: str = Field(min_length=1, max_length=12)
    font: str = ""
    generate_images: bool = False

    @model_validator(mode="after")
    def check_modes(self) -> Self:
        if not any(self.weights.values()):
            raise ValueError("weights 至少需要一个正权重")
        if set(self.style_by_mode) != set(MODES):
            raise ValueError("style_by_mode 需要分别指定 hot、nostalgia、hybrid")
        return self


class Brief(StrictModel):
    mode: DraftMode
    topic: str = Field(min_length=1, max_length=100)
    angle: str = Field(min_length=1, max_length=200)
    news_ids: list[Annotated[int, Field(gt=0)]] = Field(max_length=3)
    vault_ids: list[Annotated[int, Field(gt=0)]] = Field(max_length=1)


class Section(StrictModel):
    heading: str = Field(min_length=1, max_length=60)
    body: str = Field(min_length=1, max_length=3500)


class Article(StrictModel):
    titles: list[Annotated[str, StringConstraints(min_length=1, max_length=64)]] = Field(
        min_length=3, max_length=3
    )
    lead: str = Field(min_length=1, max_length=600)
    sections: list[Section] = Field(min_length=2, max_length=8)
    question: str = Field(min_length=1, max_length=150)


FirstComments = Annotated[list[Text], Field(min_length=2, max_length=3)]
ShortPost = Annotated[str, StringConstraints(min_length=80, max_length=150)]
Hashtag = Annotated[str, StringConstraints(pattern=r"^#[^#\s]{1,24}$")]


class Xhs(StrictModel):
    titles: list[Short] = Field(min_length=3, max_length=5)
    # 旧期次仍可查看、微调和重新打包。
    title_formulas: list[Short] = Field(default_factory=list)
    first_comments: FirstComments | Annotated[list[Text], Field(max_length=0)] = Field(
        default_factory=list
    )
    short_post: ShortPost | Literal[""] = ""
    body: str = Field(min_length=1, max_length=1000)
    hashtags: list[Hashtag]

    @model_validator(mode="after")
    def check_variants(self) -> Self:
        if self.title_formulas and len(self.title_formulas) != len(self.titles):
            raise ValueError("每个小红书标题需按顺序配一个公式标签")
        if len(set(self.first_comments)) != len(self.first_comments):
            raise ValueError("首评备选不得重复")
        return self


class Card(StrictModel):
    kind: Literal["cover", "body", "ending"]
    title: Short
    body: str = Field(min_length=1, max_length=60, pattern=r"^[^\r\n]+$")


def parse_highlight(text: str) -> tuple[str, str, str]:
    """返回大字句的前文、高亮词和后文。排版标记不占字数。"""
    match = re.fullmatch(r"([^=\r\n]*)==([^=\r\n]+)==([^=\r\n]*)", text)
    if not match or not match[2].strip() or match[2].strip() != match[2]:
        raise ValueError("请只用一对 == 标出关键词，例如「原来==装睡==也会这么累」")
    if not 8 <= len(text) - 4 <= 22:
        raise ValueError("大字句须为 8–22 字，不计高亮标记")
    return match.groups()


class SparkCard(Card):
    kind: Literal["cover"]
    color: SparkColor

    @field_validator("body")
    @classmethod
    def check_highlight(cls, value: str) -> str:
        parse_highlight(value)
        return value


class Douyin(StrictModel):
    caption: str = Field(min_length=1, max_length=60)
    hashtags: list[Hashtag] = Field(min_length=3, max_length=5)
    bgm: Text
    pinned_comments: list[Text] = Field(min_length=1, max_length=2)

    @field_validator("hashtags", "pinned_comments")
    @classmethod
    def unique(cls, items: list[str]) -> list[str]:
        if len(set(items)) != len(items):
            raise ValueError("抖音话题和置顶评论各自必须去重")
        return items


class Zhihu(StrictModel):
    question: str = Field(min_length=1, max_length=50, pattern=r"^[^\r\n]+$")
    answer: Text


class Toutiao(StrictModel):
    body: str = Field(min_length=150, max_length=400)
    image_indices: list[Annotated[int, Field(ge=1)]] = Field(
        default_factory=lambda: [1], min_length=1, max_length=3
    )


class ExtraPlatforms(StrictModel):
    douyin: Douyin | None = None
    zhihu: Zhihu | None = None
    toutiao: Toutiao | None = None
    wechat_summary: str = Field(default="", max_length=120)


class Draft(StrictModel):
    brief: Brief
    article: Article
    xhs: Xhs
    cards: list[SparkCard | Card] = Field(min_length=1, max_length=8)
    extra_platforms: ExtraPlatforms | None = None
    image_prompts: list[
        Annotated[str, StringConstraints(min_length=5, max_length=800, pattern=r"^[\x20-\x7e]+$")]
    ] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def editorial_checks(self) -> Self:
        b = self.brief
        if self.extra_platforms and self.extra_platforms.toutiao:
            post = self.extra_platforms.toutiao
            if "image_indices" not in post.model_fields_set:
                post.image_indices = list(range(1, min(len(self.cards), 3) + 1))
            pages = post.image_indices
            if len(pages) != len(set(pages)) or max(pages) > len(self.cards):
                raise ValueError("微头条配图请从本期卡片中选择 1–3 张，页码不能重复")
        if b.mode == "spark":
            if len(self.cards) != 1 or not isinstance(self.cards[0], SparkCard):
                raise ValueError("共鸣大字报只需要一张带底色的封面")
            body = self.xhs.body
            sentences = [
                s for s in re.split(r"[。！？!?…\n]+|\.(?!\d)", body) if s.strip(" ”」’\n")
            ]
            if not 20 <= len(body) <= 80 or not 1 <= len(sentences) <= 3:
                raise ValueError("共鸣大字报正文限 20–80 字、1–3 句")
            if re.search(
                r"(?:^|[\s。！？：])(?:[-*•●▪]|[（(]?[一二三四五六七八九\d]+[、)）.．](?!\d)|[①-⑨])",
                body,
            ):
                raise ValueError("共鸣大字报正文请用口语，不要分点列举")
            if any(
                word in body
                for word in (
                    "总之",
                    "不仅如此",
                    "让我们一起来看看",
                    "愿我们都能",
                    "只要努力就",
                    "你要明白",
                    "人生的意义在于",
                )
            ):
                raise ValueError("共鸣大字报请去掉套话和说教式总结")
            if len(self.xhs.first_comments) != 2:
                raise ValueError("共鸣大字报需要两条首评")
        else:
            expected = ["cover"] + ["body"] * (len(self.cards) - 2) + ["ending"]
            if (
                len(self.cards) < 5
                or [card.kind for card in self.cards] != expected
                or any(isinstance(c, SparkCard) for c in self.cards)
            ):
                raise ValueError("卡片须依次为一张封面、3~6 张正文、一张结尾")
            if bool(b.news_ids) != (b.mode in ("hot", "hybrid")) or bool(b.vault_ids) != (
                b.mode in ("nostalgia", "hybrid")
            ):
                raise ValueError("引用来源与选题模式不符")
        for items in (self.article.titles, self.xhs.titles, self.xhs.hashtags, b.news_ids):
            if len(set(items)) != len(items):
                raise ValueError("备选标题、标签和来源编号各自必须去重")
        return self


class GeneratedXhs(Xhs):
    """给模型的 JSON Schema 明确要求新字段，归档不受影响。"""

    title_formulas: list[Short] = Field(min_length=3, max_length=5)
    first_comments: FirstComments
    short_post: ShortPost
    hashtags: list[Hashtag] = Field(min_length=3, max_length=8)


class GeneratedDraft(Draft):
    xhs: GeneratedXhs
    cards: list[Card] = Field(min_length=5, max_length=8)
    # 保持普通轮换的模型请求只包含原稿件结构。二创请求使用专用必填结构。
    extra_platforms: SkipJsonSchema[ExtraPlatforms | None] = None
