"""按日期和换版时间读取既有归档，沿用流水线的排版与邮件打包逻辑。"""

import json
import platform
import re
import shutil
import subprocess
from contextlib import closing
from datetime import datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal
from zipfile import ZipFile

import yaml
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import Field

from ..cli import DB, move_issue_files
from ..generation import structure_reference
from ..ideas import Idea
from ..mailer import build_package, mail_recipient, send_mail
from ..models import (
    Card,
    Direction,
    Draft,
    ExtraPlatforms,
    OutputStyle,
    SparkCard,
    StrictModel,
    Style,
    Xhs,
)
from ..render import render_cards, wechat_package
from ..storage import TZ, News, VaultItem, connect
from .metrics import all_metrics

router = APIRouter(prefix="/api/outputs", tags=["审核与发布"])
ROOT = Path("outputs")
DAY = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
VERSION = r"[0-9]{6}-[0-9]{6}"


class Wechat(StrictModel):
    author: str
    summary: str = Field(max_length=120)
    original: bool = False
    theme: Literal["magazine", "minimal", "green"] = "magazine"


class CoverRequest(StrictModel):
    title: str = Field(default="", max_length=64, pattern=r"^[^\r\n]*$")
    style: Style | None = None


class Edits(StrictModel):
    xhs: Xhs | None = None
    extra_platforms: ExtraPlatforms | None = None
    article_md: str | None = None
    article_titles: list[str] | None = None
    cards: list[SparkCard | Card] | None = None
    card_order: list[int] | None = None
    wechat: Wechat | None = None


class Render(StrictModel):
    style: OutputStyle


class Resend(StrictModel):
    confirm: Literal[True]


class DeleteIssue(StrictModel):
    confirm: Literal[True]
    version: str


class OpenFolder(StrictModel):
    target: Literal["cards", "wechat", "root"]


def issue_folder(issue_id: str) -> Path:
    if not re.fullmatch(rf"{DAY}(~{VERSION})?", issue_id):
        raise HTTPException(404, "期号格式不正确。")
    day, _, version = issue_id.partition("~")
    folder = ROOT / day
    if version:
        folder = folder / "versions" / version
    if not (folder / "draft.json").is_file():
        raise HTTPException(404, "没有找到这一期，请刷新归档。")
    return folder


def read_issue(folder: Path):
    draft = Draft.model_validate_json((folder / "draft.json").read_bytes())
    sources = json.loads((folder / "sources.json").read_text("utf-8"))
    return draft, sources


def _branding(sources: dict):
    # 旧稿没有品牌快照，读取现行配置作为回退。仅在保存时写入归档。
    if not all(key in sources for key in ("direction", "brand", "font")):
        path = Path("config/direction.yaml")
        if not path.is_file():
            path = Path(__file__).parents[1] / "defaults/direction.yaml"
        config = Direction.model_validate(yaml.safe_load(path.read_text("utf-8")))
        for key in ("direction", "brand", "font"):
            sources.setdefault(key, getattr(config, key))


def wechat_assets(folder: Path):
    directory = folder / "wechat"
    meta = directory / "covers.json"
    if not meta.is_file():
        return None
    assets = {"lead": "lead.png", "square": "square.png", "zip": "covers.zip"}
    result = json.loads(meta.read_text("utf-8"))
    for key, name in assets.items():
        path = directory / name
        if not path.is_file():
            return None
        result[key] = f"/{path.as_posix()}?v={path.stat().st_mtime_ns}"
    return result


def _view(folder: Path, draft: Draft, sources: dict, detail: bool = True):
    day, *version = folder.relative_to(ROOT).parts
    stamp = (folder / "draft.json").stat().st_mtime_ns
    materials = [n["source"] for n in sources["news"]]
    if source := sources["vault"]:
        materials.append(f"语料 #{source['id']} · {source['title']}")
    if idea := sources.get("idea"):
        materials.append(f"选题库 #{idea['id']} · {idea['title']}")
    item = {
        "materials": materials,
        "id": f"{day}~{folder.name}" if version else day,
        "version": str(stamp),
        "day": day,
        "topic": draft.brief.topic,
        "mode": draft.brief.mode,
        "target_platform": sources.get("target_platform", "auto"),
        "radar": sources.get("radar"),
        "angle": draft.brief.angle,
        "style": sources["style"],
        "mock": sources["mock"],
        "cards": [
            f"/{p.as_posix()}?v={p.stat().st_mtime_ns}"
            for p in sorted((folder / "cards").glob("*.png"))
        ],
        "zip": f"/{folder.as_posix()}/publish.zip?v={stamp}",
        "email": f"/{folder.as_posix()}/email_preview.html?v={stamp}",
    }
    if detail:
        _branding(sources)
        item.update(
            draft=draft,
            metrics=all_metrics(item["id"]).get(item["id"], {}),
            structure=structure_reference(draft),
            brand=sources["brand"],
            wechat=Wechat.model_validate(
                {
                    "author": sources["brand"],
                    "summary": draft.extra_platforms.wechat_summary
                    if (draft.extra_platforms and draft.extra_platforms.wechat_summary)
                    else draft.article.lead[:120],
                    **(sources.get("wechat") or {}),
                }
            ),
            covers=wechat_assets(folder),
            article_md=(folder / "article.md").read_text("utf-8"),
            recipient=mail_recipient(),
        )
    return item


@router.get("")
def issues():
    result = []
    metrics = all_metrics()
    for day in sorted(ROOT.glob("*"), reverse=True):
        if not re.fullmatch(DAY, day.name):
            continue
        versions = sorted((day / "versions").glob("*"), reverse=True)
        for folder in [day, *(v for v in versions if re.fullmatch(VERSION, v.name))]:
            # 未完成的日期目录和损坏的旧稿不影响其他期次阅读。
            try:
                item = _view(folder, *read_issue(folder), detail=False)
                item["metrics"] = metrics.get(item["id"], {})
                result.append(item)
            except (FileNotFoundError, ValueError, KeyError):
                continue
    return result


@router.get("/{issue_id}")
def detail(issue_id: str):
    folder = issue_folder(issue_id)
    return _view(folder, *read_issue(folder))


@router.delete("/{issue_id}", status_code=204)
def delete_issue(issue_id: str, data: DeleteIssue):
    """按确认时看到的稿件删除。当日重新生成后，日期相同但稿件已经变了。"""
    folder = issue_folder(issue_id)
    if folder.resolve() != ROOT.resolve() / folder.relative_to(ROOT):
        raise HTTPException(403, "不能通过链接删除其他位置的稿件。")
    if str((folder / "draft.json").stat().st_mtime_ns) != data.version:
        raise HTTPException(409, "这期稿件已更新，请刷新页面后重新确认。")

    trash = DB.parent / "trash" / f"{issue_id}--{datetime.now(TZ):%Y%m%d-%H%M%S-%f}"
    trash.mkdir(parents=True)
    with closing(connect(DB)) as db, db:
        rows = db.execute("SELECT * FROM publish_metrics WHERE issue_id=?", (issue_id,)).fetchall()
        if rows:
            (trash / "metrics.json").write_text(
                json.dumps([dict(row) for row in rows], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            db.execute("DELETE FROM publish_metrics WHERE issue_id=?", (issue_id,))
        move_issue_files(folder, trash)
    if not any(folder.iterdir()):
        folder.rmdir()


@router.post("/{issue_id}/open-folder")
def open_folder(issue_id: str, data: OpenFolder, request: Request):
    """只在工作台所在的电脑上启动文件管理器。"""
    # Uvicorn 可按 X-Forwarded-For 改写 client 地址，此操作只接受本机直连。
    if (
        not request.client
        or request.client.host not in {"127.0.0.1", "::1"}
        or "x-forwarded-for" in request.headers
    ):
        raise HTTPException(403, "请在运行纸间编辑室的电脑上打开本地目录。")

    folder = issue_folder(issue_id)
    path = (folder if data.target == "root" else folder / data.target).resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise HTTPException(403, "只能打开 outputs 内的归档目录。")
    if not path.is_dir():
        raise HTTPException(404, "目录尚不存在，请先生成本期图片。")

    opener = {"Windows": "explorer", "Darwin": "open"}.get(platform.system(), "xdg-open")
    try:
        subprocess.Popen([opener, str(path)])
    except OSError as exc:
        raise HTTPException(503, f"无法启动 {opener}，请检查本机文件管理器。") from exc
    return {"message": "已请求打开本地目录。"}


@router.get("/{issue_id}/cards.zip")
def download_cards(issue_id: str, page: Annotated[list[int] | None, Query()] = None):
    """只打包所选原图，按勾选顺序输出，复用现有卡片。"""
    folder = issue_folder(issue_id)
    draft, _ = read_issue(folder)
    pages = page or list(range(1, len(draft.cards) + 1))
    if len(set(pages)) != len(pages) or not all(1 <= i <= len(draft.cards) for i in pages):
        raise HTTPException(422, "请选择本期有效且不重复的卡片页码。")
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        for i in pages:
            path = folder / "cards" / f"{i:02}.png"
            if not path.is_file() or not path.resolve().is_relative_to(ROOT.resolve()):
                raise HTTPException(404, "找不到所选卡片，请先重绘。")
            archive.write(path, path.name)
    return Response(
        data.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="cards-{issue_id}.zip"'},
    )


@router.post("/{issue_id}/wechat/covers")
def wechat_covers(issue_id: str, data: CoverRequest):
    """两种尺寸和下载包同时准备好后再替换，不改动卡片或触发发信。"""
    folder = issue_folder(issue_id)
    draft, sources = read_issue(folder)
    _branding(sources)
    title = data.title or draft.article.titles[0]
    style = data.style or ("editorial" if draft.brief.mode == "spark" else sources["style"])
    with TemporaryDirectory(dir=folder, prefix=".cover-") as tmp:
        work = Path(tmp)
        wechat_package(title, style, work, sources["day"], sources["brand"], sources["font"])
        directory = folder / "wechat"
        directory.mkdir(exist_ok=True)
        for path in work.iterdir():
            path.replace(directory / path.name)
    return wechat_assets(folder)


def _package(
    folder: Path,
    draft: Draft,
    sources: dict,
    *,
    style: OutputStyle | None = None,
    numbers: set[int] | None = None,
    resend: bool = False,
):
    _branding(sources)
    day = sources["day"]
    with TemporaryDirectory(dir=folder, prefix=".review-") as tmp:
        work = Path(tmp)
        if (folder / "illustrations").is_dir():
            shutil.copytree(folder / "illustrations", work / "illustrations")
        if style:
            updated = render_cards(
                draft.cards,
                style,
                work / "cards",
                day,
                sources["brand"],
                sources["font"],
                numbers=numbers,
            )
            sources["style"] = style
        if style or "wechat" in sources:
            (work / "sources.json").write_text(
                json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        cards = []
        for number in range(1, len(draft.cards) + 1):
            base = work if style and (numbers is None or number in numbers) else folder
            path = base / "cards" / f"{number:02}.png"
            if not path.is_file():
                raise HTTPException(409, "卡片文件不完整，请先重新渲染。")
            cards.append(path)
        package = build_package(
            work,
            draft,
            cards,
            day,
            sources["direction"],
            [News.model_validate(n) for n in sources["news"]],
            VaultItem.model_validate(sources["vault"]) if sources["vault"] else None,
            sources["mock"],
            Idea.model_validate(sources["idea"]) if sources.get("idea") else None,
        )
        if resend:
            send_mail(package)
            return {"message": "邮件服务已接受审稿包。"}
        (work / "draft.json").write_text(draft.model_dump_json(indent=2), encoding="utf-8")
        # 只有整包成功生成才更新原目录。旧版本、其他选题和配图原件保持不变。
        if style:
            (folder / "cards").mkdir(exist_ok=True)
            for card in updated:
                card.replace(folder / "cards" / card.name)
        for file in work.iterdir():
            if file.is_file():
                file.replace(folder / file.name)
    return _view(folder, draft, sources)


@router.put("/{issue_id}")
def edit(issue_id: str, changes: Edits):
    folder = issue_folder(issue_id)
    draft, sources = read_issue(folder)
    patch = {}
    if changes.wechat is not None:
        sources["wechat"] = changes.wechat.model_dump()
    if changes.xhs is not None:
        patch["xhs"] = changes.xhs
    if changes.extra_platforms is not None:
        patch["extra_platforms"] = changes.extra_platforms
    if changes.wechat and draft.extra_platforms and changes.wechat.summary:
        extra = patch.get("extra_platforms", draft.extra_platforms)
        patch["extra_platforms"] = extra.model_copy(
            update={"wechat_summary": changes.wechat.summary}
        )
    if changes.article_md is not None:
        # 还原 build_package 生成的一级标题、导语、二级章节和独立的结尾提问。
        first, *sections = re.split(r"(?m)^##[ \t]+", changes.article_md.replace("\r\n", "\n"))
        title, _, lead = first.partition("\n")
        if not title.startswith("# ") or len(sections) < 2:
            raise HTTPException(422, "请保留 # 标题、导语和至少两个 ## 章节。")
        sections[-1], separator, question = sections[-1].rstrip().rpartition("\n\n")
        if not separator:
            raise HTTPException(422, "请在末尾提问前留出一个空行。")
        selected = title[2:].strip()
        other = [t for t in changes.article_titles or draft.article.titles if t != selected]
        content = []
        for section in sections:
            heading, _, body = section.partition("\n")
            content.append({"heading": heading, "body": body})
        patch["article"] = {
            "titles": [selected, *other[-2:]],
            "lead": lead,
            "sections": content,
            "question": question,
        }
    changed = set()
    if changes.cards is not None or changes.card_order is not None:
        cards = changes.cards if changes.cards is not None else draft.cards
        if [c.kind for c in cards] != [c.kind for c in draft.cards]:
            raise HTTPException(422, "改字时请保留原卡片数量和类型。")
        if changes.card_order is not None:
            if sorted(changes.card_order) != list(range(1, len(cards) + 1)):
                raise HTTPException(422, "请按顺序提交全部页码，每张卡只能出现一次。")
            # 文案随图移动，封面和金句的视觉角色由新位置决定。
            cards = [
                cards[number - 1].model_copy(update={"kind": slot.kind})
                for slot, number in zip(draft.cards, changes.card_order)
            ]
            if draft.extra_platforms and draft.extra_platforms.toutiao and not changes.extra_platforms:
                # 复用的微头条配图随卡片移动，保持选中的图片内容。
                extra = patch.get("extra_platforms", draft.extra_platforms).model_copy(deep=True)
                if extra.toutiao:
                    extra.toutiao.image_indices = [
                        changes.card_order.index(i) + 1 for i in extra.toutiao.image_indices
                    ]
                patch["extra_platforms"] = extra
        changed = {
            i for i, (before, after) in enumerate(zip(draft.cards, cards), 1) if before != after
        }
        patch["cards"] = cards
    if not patch and changes.wechat is None:
        raise HTTPException(422, "请选择要保存的文案。")
    revised = Draft.model_validate({**dict(draft), **patch})
    return _package(
        folder, revised, sources, style=sources["style"] if changed else None, numbers=changed
    )


@router.put("/{issue_id}/cards/{number}")
def edit_card(issue_id: str, number: int, card: SparkCard | Card):
    """页码从 1 开始，单页重绘仍使用原始总页数和页码。"""
    folder = issue_folder(issue_id)
    draft, sources = read_issue(folder)
    if not 1 <= number <= len(draft.cards):
        raise HTTPException(404, "卡片页码不存在。")
    if card.kind != draft.cards[number - 1].kind or isinstance(card, SparkCard) != (
        draft.brief.mode == "spark"
    ):
        raise HTTPException(422, "卡片类型不能改变。")
    draft.cards[number - 1] = card
    return _package(folder, draft, sources, style=sources["style"], numbers={number})


@router.post("/{issue_id}/render")
def redraw(issue_id: str, data: Render):
    folder = issue_folder(issue_id)
    draft, sources = read_issue(folder)
    if (data.style == "viral_quote") != (draft.brief.mode == "spark"):
        raise HTTPException(422, "单图和多页稿件请使用各自的模板。")
    return _package(folder, draft, sources, style=data.style)


@router.post("/{issue_id}/resend")
def resend(issue_id: str, data: Resend):
    folder = issue_folder(issue_id)
    return _package(folder, *read_issue(folder), resend=True)
