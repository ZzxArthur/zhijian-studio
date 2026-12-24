from pathlib import Path
from tempfile import TemporaryDirectory
from typing import get_args

import pytest
from PIL import Image

from pipeline.models import Card, Style
from pipeline.render import render_cards


@pytest.mark.parametrize("style", get_args(Style))
def test_render_with_long_text_and_font_fallback(style):
    # Full-size limits, a long unbroken Latin word, and literal HTML in user text.
    cards = [
        Card(kind="cover", title="夏日的记忆" * 4, body="你还记得那支六角铅笔吗？" * 5),
        Card(kind="body", title="W" * 20, body="W" * 60),
        Card(kind="body", title="<b>不是标签</b>", body="“再听一遍！”"),
        Card(kind="body", title="长长的播放列表", body="那盘磁带，一面三十分钟。"),
        Card(kind="ending", title="夏日的记忆" * 4, body="旋转的磁带" * 12),
    ]
    with TemporaryDirectory(dir=Path.cwd()) as tmp:
        directory = Path(tmp) / "cards"
        paths = render_cards(
            cards, style, directory, "2026-12-12", "我的时光记忆" * 2, font="Missing font"
        )
        assert paths == [directory / f"{i:02}.png" for i in range(1, 6)]
        for path in paths:
            with Image.open(path) as image:
                assert image.format == "PNG"
                assert image.size == (1080, 1440)
                dark, light = image.convert("L").getextrema()
                assert light - dark > 120
