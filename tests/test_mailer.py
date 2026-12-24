from base64 import b64decode
from email import policy
from email.parser import BytesParser
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

import pytest
from bs4 import BeautifulSoup
from PIL import Image

from pipeline.generation import mock_draft
from pipeline.mailer import build_package, send_mail
from pipeline.models import Draft
from pipeline.storage import News, VaultItem


@pytest.fixture
def package():
    draft = Draft.model_validate(
        {
            "brief": {
                "mode": "hybrid",
                "topic": "当磁带遇见云音乐",
                "angle": "收藏变得更容易了吗？",
                "news_ids": [1],
                "vault_ids": [8],
            },
            "article": {
                "titles": ["一盘歌的重量", "丢不掉的磁带", "过去的歌单"],
                "lead": "音乐还在。",
                "sections": [
                    {"heading": "倒带", "body": "**铅笔**也能放歌。\n\n<script>1</script>"},
                    {"heading": "快进", "body": "![图](https://tracker.example/a)\n\n点开收藏。"},
                ],
                "question": "你上次听的是哪一首？",
            },
            "xhs": {
                "titles": ["铅笔的另一种用法", "倒带听歌", "重听 A 面"],
                "body": "🎵 旧磁带\n\n新歌单 <b>",
                "hashtags": ["#磁带", "#怀旧", "#音乐"],
            },
            "cards": [
                {"kind": kind, "title": "题", "body": "文"}
                for kind in ("cover", "body", "body", "body", "ending")
            ],
        }
    )
    news = News(title="今日音乐 & 新闻", url="https://example.org/a", source="例刊")
    vault = VaultItem(
        id=8,
        title="磁带",
        category="nostalgia",
        content="铅笔倒带",
        source="随笔",
        used_count=0,
        last_used_at=None,
        created_at="2026-01-02",
    )
    with TemporaryDirectory(dir=Path.cwd()) as directory:
        output = Path(directory)
        cards = [output / f"{i:02}.png" for i in range(1, 6)]
        for card in cards:
            Image.new("RGB", (60, 80), "green").save(card)
        (output / "illustrations").mkdir()
        Image.new("RGB", (20, 20)).save(output / "illustrations/01.png")
        yield build_package(output, draft, cards, "2026-02-01", "日常", [news], vault, True)


def test_local_package(package):
    html = (package.archive.parent / "email_preview.html").read_text(encoding="utf-8")
    document = BeautifulSoup(html, "html.parser")
    assert "作者首评备选" not in document.text and "短动态" not in document.text
    assert "模拟稿" in document.text and "语料 #8" in document.text
    assert "旧磁带" in document.text and "新歌单 <b>" in document.text
    assert "过去的歌单" in document.text and "重听 A 面" in document.text
    assert document.find("a", href="https://example.org/a").text == "今日音乐 & 新闻"
    assert document.find("strong", string="铅笔") and not document.script
    assert (
        len(document.select('img[src^="data:image/jpeg;base64,"]'))
        == len(document.select("img"))
        == 5
    )
    assert package.html.count("cid:") == 5 and "data:image/" not in package.html
    with ZipFile(package.archive) as archive:
        assert set(archive.namelist()) == {
            "article.md",
            "xhs_post.txt",
            "illustrations/01.png",
            *(f"cards/{i:02}.png" for i in range(1, 6)),
        }
        assert archive.read("article.md").decode().startswith("# 一盘歌的重量\n")
        assert archive.read("xhs_post.txt").decode().endswith("#磁带 #怀旧 #音乐\n")
        assert archive.read("cards/01.png") == (package.archive.parent / "01.png").read_bytes()


@pytest.mark.parametrize(
    "security,connection,port", [("ssl", "SMTP_SSL", 465), ("starttls", "SMTP", 587)]
)
def test_smtp_mime(package, security, connection, port):
    config = {
        "SMTP_USER": "writer@example.org",
        "MAIL_TO": "review@example.org",
        "SMTP_PASSWORD": "token",
        "SMTP_SECURITY": security,
    }
    with (
        patch.dict("os.environ", config, clear=True),
        patch("pipeline.mailer.smtplib." + connection) as smtp,
    ):
        send_mail(package)
    assert smtp.call_args.args == ("smtp.qq.com", port)
    client = smtp.return_value.__enter__.return_value
    assert client.starttls.called == (security == "starttls")
    client.login.assert_called_once_with("writer@example.org", "token")
    message = client.send_message.call_args.args[0]
    message = BytesParser(policy=policy.default).parsebytes(message.as_bytes())
    assert message["To"] == "review@example.org"
    assert message.get_body(("plain",)).get_content().strip() == package.plain
    html = message.get_body(("html",)).get_content()
    parts = [part for part in message.walk() if part.get_content_disposition() == "inline"]
    assert len(parts) == 5
    for part in parts:
        cid = part["Content-ID"].strip("<>")
        assert f"cid:{cid}" in html and part.get_content() == package.thumbnails[cid]
    assert next(message.iter_attachments()).get_content() == package.archive.read_bytes()


def test_resend_attachments(package):
    config = {
        "MAIL_PROVIDER": "resend",
        "MAIL_FROM": "writer@example.org",
        "MAIL_TO": "review@example.org",
        "RESEND_API_KEY": "token",
    }
    with patch.dict("os.environ", config, clear=True), patch("pipeline.mailer.httpx.post") as post:
        send_mail(package)
    post.return_value.raise_for_status.assert_called_once_with()
    assert post.call_args.args == ("https://api.resend.com/emails",)
    payload = post.call_args.kwargs["json"]
    assert payload["to"] == ["review@example.org"]
    *images, archive = payload["attachments"]
    assert len(images) == 5
    assert all("cid:" + image["content_id"] in payload["html"] for image in images)
    assert b64decode(archive["content"]) == package.archive.read_bytes()


def test_new_email_options_stay_out_of_copy_ready_post():
    news = [News(title="旧唱片", source="日报", url="https://example.org/record")]
    draft = mock_draft("hot", "唱片", news, None)
    xhs = draft.xhs
    xhs.titles.extend(["第四个标题", "第五个标题"])
    xhs.title_formulas.extend(["干货清单", "反常识争议"])
    xhs.first_comments.append("你喜欢 <A 面> 还是 B 面？")
    with TemporaryDirectory(dir=Path.cwd()) as tmp:
        mail = build_package(Path(tmp), draft, [], "2026-12-12", "音乐", news, None, True)
        doc = BeautifulSoup(mail.html, "html.parser")
        assert (
            doc.find("td", string="E").find_next_sibling("td").get_text(strip=True)
            == "第五个标题反常识争议"
        )
        for item in [*xhs.title_formulas, *xhs.first_comments, xhs.short_post]:
            assert item in doc.text and item in mail.plain
        with ZipFile(mail.archive) as archive:
            assert archive.read("xhs_post.txt").decode() == (
                f"{xhs.titles[0]}\n\n{xhs.body}\n\n{' '.join(xhs.hashtags)}\n"
            )
