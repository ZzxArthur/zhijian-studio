from pathlib import Path
from tempfile import TemporaryDirectory
from typing import get_args

import pytest
from PIL import Image

from pipeline.models import Style
from pipeline.render import render_wechat_covers


@pytest.mark.parametrize("style", get_args(Style))
@pytest.mark.parametrize("title", ["走过旧时光的街道" * 8, "W" * 64], ids=["chinese", "unbroken"])
def test_wechat_covers_reflow_full_titles(style, title):
    with TemporaryDirectory(dir=Path.cwd()) as tmp:
        output = Path(tmp) / "wechat"
        files = render_wechat_covers(
            title, style, output, "2026-12-12", "我的时光记忆" * 2, font="Missing font"
        )
        assert files == [output / "lead.png", output / "square.png"]
        for path, size in zip(files, [(900, 383), (500, 500)], strict=True):
            width, height = size
            with Image.open(path) as image:
                assert image.format == "PNG" and image.size == size
                # 横图的文、图分居左右，方图的文、图分居上下，单独检查两区都有可见内容。
                if width > height:
                    regions = [(65, 95, 398, 329), (511, 96, 812, 320)]
                else:
                    regions = [(58, 91, 442, 205), (66, 309, 439, 450)]
                for box in regions:
                    lo, hi = image.crop(box).convert("L").getextrema()
                    assert hi - lo > 60, (path.name, box)
