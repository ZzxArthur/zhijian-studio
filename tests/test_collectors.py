from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

from pipeline.collectors import collect


def test_collect_mixed_sources(monkeypatch):
    now = int(datetime.now().timestamp())
    rss = """<rss version="2.0"><channel>
      <item><title>太早</title><link>https://example.org/old</link>
      <pubDate>Thu, 01 Jan 1970 00:00:00 GMT</pubDate></item>
      <item><title>订阅</title><link>/article</link>
      <description><![CDATA[<p>原有摘要</p>]]></description></item>
    </channel></rss>"""
    atom = """<feed xmlns="http://www.w3.org/2005/Atom">
      <entry><title>Atom</title><link href="https://example.org/two"/>
      <summary>保留摘要</summary></entry></feed>"""

    def handle(request):
        match request.url.path:
            case "/rss":
                return httpx.Response(200, text=rss)
            case "/atom":
                return httpx.Response(200, text=atom)
            case "/dailyhot":
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            {"title": "坏链接", "url": "javascript:alert(1)"},
                            {"title": "下榜", "timestamp": 3600, "url": "/old"},
                            {
                                "title": "热榜",
                                "timestamp": now * 1000,
                                "url": "/hot",
                                "desc": "说明",
                            },
                            {"title": "超出配额", "timestamp": now, "url": "/other"},
                        ]
                    },
                )
            case "/article":
                return httpx.Response(
                    200, text="<article><p>正确的正文一</p><p>正文二</p></article>"
                )
            case "/broken" | "/two" | "/hot":
                return httpx.Response(503)
            case _:
                raise AssertionError(f"不应访问 {request.url}")

    client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: client(transport=httpx.MockTransport(handle), **kw)
    )
    with TemporaryDirectory(dir=".") as root:
        path = Path(root) / "sources.yaml"
        path.write_text(
            """limit_per_source: 1
extract_text: true
sources:
  - {kind: rss, name: 不可用, url: https://example.org/broken}
  - {kind: rss, name: 已停用, url: https://example.org/disabled, enabled: false}
  - {kind: rss, name: 订阅, url: https://example.org/rss}
  - {kind: rss, name: 动态, url: https://example.org/atom}
  - {kind: dailyhot, name: 热榜, url: https://example.org/dailyhot}
""",
            encoding="utf-8",
        )
        items = collect(path)
    assert [item.title for item in items] == ["订阅", "Atom", "热榜"]
    assert [item.summary for item in items] == ["正确的正文一\n正文二", "保留摘要", "说明"]
    assert items[0].url == "https://example.org/article"
    assert int(datetime.fromisoformat(items[2].published_at).timestamp()) == now
