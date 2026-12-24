from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import get_args

import pytest
from PIL import Image, ImageColor

from pipeline.models import SparkCard, SparkColor, parse_highlight
from pipeline.render import _page, render_cards, templates


def test_single_highlight_required():
    assert parse_highlight("原来==放假前一晚==比放假还快乐") == (
        "原来",
        "放假前一晚",
        "比放假还快乐",
    )
    for invalid in (
        "原来放假前一晚比放假还快乐",
        "原来==放假前一晚比放假还快乐",
        "原来== ==比放假还快乐",
        "原来==放假==前一晚比放假还==快乐==",
        "==短==短短短短短短",
        "==长==" + "长" * 22,
    ):
        with pytest.raises(ValueError):
            parse_highlight(invalid)


def test_viral_quote_png():
    card = SparkCard(
        kind="cover", title="放假", body="原来==放假前一晚==比放假还快乐", color="#FFFCE0"
    )
    with TemporaryDirectory(dir=Path.cwd()) as tmp:
        paths = render_cards([card], "viral_quote", Path(tmp), "2026-12-12", "纸间")
        assert paths == [Path(tmp) / "01.png"]
        with Image.open(paths[0]) as image:
            assert image.size == (1080, 1440)
            assert image.getpixel((0, 0)) == ImageColor.getrgb(card.color)
            colors = image.getcolors(maxcolors=image.width * image.height)
            assert any(rgb == (44, 44, 44) and count > 1000 for count, rgb in colors)
            assert any(g - r > 60 and b - r > 60 and count > 1000 for count, (r, g, b) in colors)


def test_live_preview_reflows_all_colors_and_escapes_text():
    card = SparkCard(
        kind="cover", title="不印刷", body="原来==<b>哈</b>==也能写进故事里", color="#FFFCE0"
    )
    html = templates.get_template("viral_quote.html").render(card=card, font="Missing font")
    with _page(1080, 1440) as page:
        page.set_content(
            "<script>onmessage = e => window.result = e.data</script>"
            f'<iframe sandbox="allow-scripts" width="1080" height="1440" srcdoc="{escape(html)}"></iframe>'
        )
        page.wait_for_function("window.result === 'card-ready'")
        frame = page.frames[1]
        assert frame.locator("mark").text_content() == "<b>哈</b>"
        assert frame.locator("b").count() == 0
        samples = [
            "==你家==吃完饭谁洗碗",
            "原来小说里==踩断树枝==被发现是真的",
            "你们家小孩真的会把==压岁钱==存进银行还是花掉了",
            "==夏==" + "天" * 21,
            "我也想问==<img>==",
        ]
        for color, body in zip(get_args(SparkColor), samples, strict=True):
            page.evaluate(
                """msg => {
                    window.result = null
                    frames[0].postMessage(msg, '*')
                }""",
                {"type": "spark-preview", "body": body, "color": color},
            )
            page.wait_for_function("window.result !== null")
            assert page.evaluate("window.result") == "card-ready"
            assert frame.locator("mark").text_content() == parse_highlight(body)[1]
            assert frame.locator("h1").text_content() == body.replace("==", "")
            assert frame.locator("img").count() == 0
            assert frame.evaluate("getComputedStyle(document.body).backgroundColor") == (
                f"rgb{ImageColor.getrgb(color)}"
            )
