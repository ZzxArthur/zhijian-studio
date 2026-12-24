"""组装本地审稿包，使用同一模板发送带内联预览的邮件。"""

import os
import smtplib
import ssl
from base64 import b64encode
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import httpx
from jinja2 import Environment, PackageLoader
from markdown_it import MarkdownIt
from markupsafe import Markup
from PIL import Image

from .ideas import KIND_LABELS, Idea
from .models import Draft
from .storage import News, VaultItem

MODES = {
    "hot": "热点解读",
    "nostalgia": "怀旧随笔",
    "hybrid": "新旧对谈",
    "idea": "选题库创作",
    "spark": "共鸣大字报",
}


@dataclass
class MailPackage:
    subject: str
    plain: str
    html: str
    thumbnails: dict[str, bytes]
    archive: Path


def build_package(
    output: Path,
    draft: Draft,
    cards: list[Path],
    day: str,
    direction: str,
    news: list[News],
    vault: VaultItem | None,
    mock: bool,
    idea: Idea | None = None,
) -> MailPackage:
    article, xhs, brief = draft.article, draft.xhs, draft.brief
    tags = " ".join(xhs.hashtags)
    article_text = "\n\n".join(
        [
            f"# {article.titles[0]}",
            article.lead,
            *(f"## {s.heading}\n\n{s.body}" for s in article.sections),
            article.question,
        ]
    )
    post_text = f"{xhs.titles[0]}\n\n{xhs.body}\n\n{tags}"
    article_file, post_file = output / "article.md", output / "xhs_post.txt"
    article_file.write_text(article_text + "\n", encoding="utf-8")
    post_file.write_text(post_text + "\n", encoding="utf-8")

    archive = output / "publish.zip"
    thumbnails = {}
    extra = draft.extra_platforms
    other_posts = {}
    if extra:
        if extra.douyin:
            dy = extra.douyin
            other_posts["douyin.txt"] = (
                f"{dy.caption}\n{' '.join(dy.hashtags)}\n\n配乐建议 · {dy.bgm}\n\n置顶评论备选\n"
                + "\n".join(dy.pinned_comments)
            )
        if extra.zhihu:
            other_posts["zhihu.md"] = f"# {extra.zhihu.question}\n\n{extra.zhihu.answer}"
        if extra.toutiao:
            other_posts["toutiao.txt"] = extra.toutiao.body
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as zip_file:
        zip_file.write(article_file, article_file.name)
        zip_file.write(post_file, post_file.name)
        for name, text in other_posts.items():
            zip_file.writestr(name, text + "\n")
        for illustration in sorted((output / "illustrations").glob("*.png")):
            zip_file.write(illustration, f"illustrations/{illustration.name}")
        for card in cards:
            zip_file.write(card, f"cards/{card.name}")
            with Image.open(card) as image:
                image.thumbnail((360, 480))
                buffer = BytesIO()
                image.convert("RGB").save(buffer, "JPEG", quality=86)
                thumbnails[f"card-{card.stem}@pipeline.local"] = buffer.getvalue()

    markdown = MarkdownIt("commonmark", {"html": False}).disable("image")
    template = Environment(loader=PackageLoader("pipeline"), autoescape=True).get_template(
        "email.html"
    )
    mode = MODES[brief.mode]
    context = {
        "day": day,
        "mode": mode,
        "direction": direction,
        "mock": mock,
        "brief": brief,
        "article": article,
        "xhs": xhs,
        "extra": extra,
        "news": news,
        "vault": vault,
        "idea": idea,
        "idea_kind": KIND_LABELS[idea.kind] if idea else "",
        "sections": [(s.heading, Markup(markdown.render(s.body))) for s in article.sections],
    }
    preview = template.render(
        **context,
        images=[
            f"data:image/jpeg;base64,{b64encode(data).decode()}" for data in thumbnails.values()
        ],
    )
    (output / "email_preview.html").write_text(preview, encoding="utf-8")
    html = template.render(**context, images=[f"cid:{cid}" for cid in thumbnails])
    subject = f"{'【模拟】' if mock else ''}【待审】{day} · {mode} · {brief.topic}"
    refs = [f"{item.source} · {item.title} {item.url}" for item in news]
    if vault:
        refs.append(f"语料 #{vault.id} · {vault.title} · {vault.source}\n{vault.content}")
    if idea:
        refs.append(f"选题库 #{idea.id} · {idea.title}\n{idea.summary}\n{idea.question}")
    blocks = [subject, brief.angle]
    if xhs.title_formulas:
        blocks.append(
            "小红书备选标题\n"
            + "\n".join(
                f"【{formula}】{title}"
                for title, formula in zip(xhs.titles, xhs.title_formulas, strict=True)
            )
        )
    blocks.append(post_text)
    if xhs.first_comments:
        blocks.append("作者首评备选\n" + "\n".join(xhs.first_comments))
    if xhs.short_post:
        blocks.append(f"短动态（朋友圈 · 即刻 · 视频号）\n{xhs.short_post}")
    plain = "\n\n".join([*blocks, article_text, *other_posts.values(), *refs])
    return MailPackage(" ".join(subject.splitlines()), plain, html, thumbnails, archive)


def mail_recipient() -> str:
    return (os.getenv("MAIL_TO") or "").strip()


def send_mail(package: MailPackage) -> None:
    provider = os.getenv("MAIL_PROVIDER", "smtp").strip().lower()
    recipient = mail_recipient()
    if not recipient:
        raise RuntimeError("请设置 MAIL_TO 后再发送审稿邮件。")
    sender = os.getenv("MAIL_FROM")
    if provider == "resend":
        api_key = os.getenv("RESEND_API_KEY")
        if not sender or not api_key:
            raise RuntimeError("Resend 需设置 MAIL_FROM 和 RESEND_API_KEY。")
        attachments = [
            {
                "filename": cid.split("@")[0] + ".jpg",
                "content": b64encode(data).decode(),
                "content_id": cid,
                "content_type": "image/jpeg",
            }
            for cid, data in package.thumbnails.items()
        ]
        attachments.append(
            {
                "filename": package.archive.name,
                "content": b64encode(package.archive.read_bytes()).decode(),
            }
        )
        response = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "from": sender,
                "to": [recipient],
                "subject": package.subject,
                "text": package.plain,
                "html": package.html,
                "attachments": attachments,
            },
            timeout=60,
        )
        response.raise_for_status()
        return

    if provider != "smtp":
        raise RuntimeError("MAIL_PROVIDER 仅支持 smtp 或 resend。")
    user, password = os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD")
    if not user or not password:
        raise RuntimeError("SMTP 需设置 SMTP_USER 和 SMTP_PASSWORD（邮箱授权码）。")
    host = os.getenv("SMTP_HOST", "smtp.qq.com")
    security = os.getenv("SMTP_SECURITY", "ssl").strip().lower()
    if security not in {"ssl", "starttls"}:
        raise RuntimeError("SMTP_SECURITY 仅支持 ssl 或 starttls。")
    port = int(os.getenv("SMTP_PORT") or (465 if security == "ssl" else 587))

    message = EmailMessage()
    message["From"] = sender or user
    message["To"] = recipient
    message["Subject"] = package.subject
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid()
    message.set_content(package.plain)
    message.add_alternative(package.html, subtype="html")
    html_part = message.get_payload()[1]
    for cid, data in package.thumbnails.items():
        html_part.add_related(
            data, maintype="image", subtype="jpeg", disposition="inline", cid=f"<{cid}>"
        )
    message.add_attachment(
        package.archive.read_bytes(),
        maintype="application",
        subtype="zip",
        filename=package.archive.name,
    )
    context = ssl.create_default_context()
    connection = (
        smtplib.SMTP_SSL(host, port, timeout=60, context=context)
        if security == "ssl"
        else smtplib.SMTP(host, port, timeout=60)
    )
    with connection as client:
        if security == "starttls":
            client.starttls(context=context)
        client.login(user, password)
        client.send_message(message)
