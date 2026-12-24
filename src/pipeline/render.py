"""Render self-contained, print-sized HTML pages with a single Chromium session."""

import json
import os
from contextlib import contextmanager
from pathlib import Path
from zipfile import ZipFile

from jinja2 import ChoiceLoader, Environment, PackageLoader, StrictUndefined
from playwright.sync_api import sync_playwright

from .models import Card, Style
from .photos import PHOTO_STYLES, pick_photo_uris_for_cards, pick_single_photo_uri

templates = Environment(
    loader=PackageLoader("pipeline", "templates/cards"),
    autoescape=True,
    undefined=StrictUndefined,
)


wechat = templates.overlay(
    loader=ChoiceLoader([PackageLoader("pipeline", "templates/wechat"), templates.loader])
)


@contextmanager
def _page(width: int, height: int):
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "0")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=os.getenv("CHROMIUM_EXECUTABLE_PATH") or None,
        )
        yield browser.new_page(viewport={"width": width, "height": height}, locale="zh-CN")
        browser.close()


def render_cards(
    cards: list[Card],
    style: str,
    directory: Path,
    day: str,
    brand: str,
    font: str = "",
    *,
    numbers: set[int] | None = None,
    photo_id: str | None = None,
) -> list[Path]:
    template = templates.get_template(f"{style}.html")
    directory.mkdir(parents=True, exist_ok=True)
    photo_uris = (
        pick_photo_uris_for_cards(cards, photo_id=photo_id)
        if style in PHOTO_STYLES
        else ["" for _ in cards]
    )
    files = []
    with _page(1080, 1440) as page:
        for number, card in enumerate(cards, 1):
            if numbers is not None and number not in numbers:
                continue
            html = template.render(
                card=card,
                number=number,
                total=len(cards),
                day=day,
                brand=brand,
                font=font,
                photo_uri=photo_uris[number - 1],
            )
            page.set_content(html)
            fits = page.evaluate("window.cardFits")
            if not fits:
                raise ValueError(f"第 {number} 张卡片排版超出画布，请缩短文字或更换字体")
            path = directory / f"{number:02}.png"
            page.screenshot(path=path, type="png")
            files.append(path)
    return files


def render_wechat_covers(
    title: str, style: Style, directory: Path, day: str, brand: str, font: str = ""
) -> list[Path]:
    """从原主题的封面插图独立排版公众号首图和方图，沿用浏览器实测换行。"""
    photo_uri = pick_single_photo_uri(title) if style in PHOTO_STYLES else ""
    html = wechat.get_template("cover.html").render(
        style=style,
        card={"kind": "cover", "title": title, "body": ""},
        number=1,
        total=1,
        day=day,
        brand=brand,
        font=font,
        photo_uri=photo_uri,
    )
    directory.mkdir(parents=True, exist_ok=True)
    files = []
    with _page(900, 383) as page:
        for name in ("lead", "square"):
            if name == "square":
                page.set_viewport_size({"width": 500, "height": 500})
            page.set_content(html)
            if not page.evaluate("window.cardFits"):
                raise ValueError("公众号封面标题排版超出画布，请缩短标题或更换字体")
            path = directory / f"{name}.png"
            page.screenshot(path=path, type="png")
            files.append(path)
    return files


def wechat_package(title: str, style: Style, directory: Path, day: str, brand: str, font: str):
    """首次生成与审核重绘共用同一组封面和元数据。"""
    images = render_wechat_covers(title, style, directory, day, brand, font)
    with ZipFile(directory / "covers.zip", "w") as archive:
        for path in images:
            archive.write(path, path.name)
    (directory / "covers.json").write_text(
        json.dumps({"title": title, "style": style}, ensure_ascii=False), encoding="utf-8"
    )
