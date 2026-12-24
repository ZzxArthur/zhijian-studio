"""本地命令和每日生产流程。所有工作文件均相对于命令运行目录。"""

import json
import logging
import os
import random
import shutil
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import datetime
from pathlib import Path
from smtplib import SMTPException
from tempfile import TemporaryDirectory
from typing import Annotated, Literal

import httpx
import typer
import yaml
from dotenv import load_dotenv
from openai import OpenAIError
from playwright.sync_api import Error as BrowserError
from pydantic import ValidationError

from . import matrix
from .collectors import Sources, collect, collect_reports
from .generation import generate_draft, illustrate, mock_draft, polish_draft
from .ideas import init_ideas, read_ideas
from .mailer import build_package, send_mail
from .models import Direction, DraftMode, OutputStyle, TargetPlatform
from .radar import daily_source_names, get_radar_item, radar_preferences, save_reports
from .render import render_cards, wechat_package
from .spark import ANGLES
from .storage import (
    CATEGORIES,
    DB,
    TZ,
    News,
    VaultInput,
    add_vault,
    connect,
    fresh_news,
    import_vault,
    list_vault,
    mark_used,
    move_metrics,
    pick_vault,
    relevance,
)

DEFAULTS = Path(__file__).with_name("defaults")
CONFIG = Path("config")
app = typer.Typer(
    no_args_is_help=True,
    pretty_exceptions_show_locals=False,
    help="采集素材，生成图文，并投递到审稿邮箱。",
)
vault = typer.Typer(no_args_is_help=True, help="管理个人语料与使用记录。")
app.add_typer(vault, name="vault")


@app.command()
def init(seed: bool = typer.Option(True, help="在空库中添加 10 条示例。")):
    """初始化目录、缺失的业务配置和数据库，保留已有设置。"""
    for directory in (CONFIG, DB.parent / "imports", Path("outputs")):
        directory.mkdir(parents=True, exist_ok=True)
    for name in ("direction.yaml", "sources.yaml", "sensitive_words.yaml", "benchmarks.yaml"):
        if not (CONFIG / name).exists():
            shutil.copyfile(DEFAULTS / name, CONFIG / name)
    with closing(connect(DB)) as db:
        if seed and not db.execute("SELECT 1 FROM vault LIMIT 1").fetchone():
            import_vault(db, DEFAULTS / "seed.json")
        count = db.execute("SELECT count(*) FROM vault").fetchone()[0]
    init_ideas(seed)
    typer.echo(f"初始化完成 · {DB} · 共 {count} 条语料 · 编辑 config/direction.yaml 可调整方向")


@vault.command(name="import")
def import_file(file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True)]):
    """批量导入 JSON 数组、CSV 或带 YAML 头的 Markdown。"""
    with closing(connect(DB)) as db:
        typer.echo(f"新增 {import_vault(db, file)} 条，重复内容已跳过。")


@vault.command(name="add")
def add(
    category: str = typer.Option(..., prompt="类别（" + " / ".join(CATEGORIES) + "）"),
    title: str = typer.Option(..., prompt="标题"),
    content: str = typer.Option(..., prompt="正文"),
    source: str = "",
    era_or_year: str = "",
    tags: str = "",
    mood: str = "",
):
    """快速录入一条语料，标签用逗号分隔。"""
    item = VaultInput(
        category=category,
        title=title,
        content=content,
        source=source,
        era_or_year=era_or_year,
        tags=tags,
        mood=mood,
    )
    with closing(connect(DB)) as db:
        item_id = add_vault(db, item)
    typer.echo(f"已添加 #{item_id}" if item_id else "语料内容重复，已跳过。")


@vault.command(name="list")
def show_vault():
    """列出全部语料及使用次数、上次采用时间。"""
    with closing(connect(DB)) as db:
        for item in list_vault(db):
            typer.echo(
                f"#{item.id} [{item.category}] {item.title} · {item.used_count} 次 · "
                f"{item.last_used_at or '未使用'} · {', '.join(item.tags)}"
            )


def select_material(
    db: sqlite3.Connection,
    config: Direction,
    mode: str,
    topic: str,
    weekday: int,
    mock: bool,
    live: bool,
    log: Callable[[str], None] = typer.echo,
    prior: dict | None = None,
    spark_index: int = 0,
):
    chosen: DraftMode = mode
    if mode == "auto":
        chosen = (
            config.schedule.get(weekday)
            or random.choices(list(config.weights), weights=list(config.weights.values()), k=1)[0]
        )
    banned = [word.casefold() for word in config.banned_topics]
    if any(word in topic.casefold() for word in banned):
        raise ValueError("指定选题包含禁用话题，请调整选题或方向配置")
    excluded = {n["url"] for n in prior["news"]} if prior else set()
    if chosen == "spark":
        if mock and not live:
            return chosen, [], None
        # 前三种切入优先用生活语料，轻争议、指定选题和实时采集优先看匹配的新闻。
        query = topic or ("日常", "自嘲调侃", "校园毕业童年", "")[spark_index]
        spark_vault = pick_vault(
            db,
            query,
            config.interests,
            banned,
            config.cooldown_days,
            require_match=bool(topic),
            exclude_id=prior["vault"]["id"] if prior and prior["vault"] else None,
        )
        if spark_vault and query and not topic and not live:
            return chosen, [], spark_vault
    if mock and not live:
        items = [
            News(
                title=topic or "模拟音乐馆试放整面专辑",
                url="https://example.org/music",
                source="离线虚构示例",
                summary="一家虚构的音乐馆把播放键分成两种，一种选单曲，一种从唱片的第一首开始听。",
            )
        ]
        if items[0].url in excluded:
            items = [
                News(
                    title=topic or "模拟图书馆开放手写借书卡体验",
                    url="https://example.org/library",
                    source="离线虚构示例",
                    summary="一家虚构的图书馆让读者把推荐语写在借书卡背面，留给下一位借阅的人。",
                )
            ]
    else:
        items = fresh_news(db, collect(CONFIG / "sources.yaml"))
        log(f"本次采集到 {len(items)} 条去重后未报道的素材。")

    ranked = []
    for item in items:
        if item.url in excluded:
            continue
        text = f"{item.title} {item.summary}".casefold()
        if any(word in text for word in banned):
            continue
        score = relevance(text, topic, config.interests)
        if not topic or score[0]:
            ranked.append((score, item))
    ranked.sort(key=lambda pair: (pair[0], pair[1].published_at), reverse=True)
    news = [item for _, item in ranked[:6]]
    if chosen == "spark":
        return chosen, news, None if news else spark_vault
    if chosen != "nostalgia" and not news:
        if mode != "auto":
            raise ValueError("没有匹配的未报道新闻，请检查来源或改用 --mode nostalgia")
        log("没有匹配的新资讯，自动切换到语料专题。")
        chosen = "nostalgia"

    item = None
    if chosen != "hot":
        query = topic or (
            "磁带" if mock and not live else news[0].title if chosen == "hybrid" else ""
        )
        item = pick_vault(
            db,
            query,
            config.interests,
            banned,
            config.cooldown_days,
            require_match=bool(mode == "auto" and topic and news),
            exclude_id=prior["vault"]["id"] if prior and prior["vault"] else None,
        )
        if item is None:
            if mode != "auto" or not news:
                raise ValueError("没有可用语料，请先用 pipeline vault add 或 import 补充")
            log("没有匹配的语料，自动切换到热点模式。")
            chosen = "hot"
    return chosen, news if chosen != "nostalgia" else [], item


@app.command()
def run(
    mode: Literal["auto", "hot", "nostalgia", "hybrid", "spark"] = "auto",
    topic: str = typer.Option("", help="指定选题，优先于 direction.yaml。"),
    dry_run: bool = typer.Option(False, "--dry-run", help="只生成审稿包，不发邮件。"),
    mock_llm: bool = typer.Option(False, "--mock-llm", help="使用离线素材和模拟稿，不调用模型。"),
    idea_id: int | None = typer.Option(None, min=1, help="只使用选题库中指定编号的材料。"),
    live_sources: bool = typer.Option(False, "--live-sources", help="模拟稿也使用真实采集。"),
    radar_id: int | None = typer.Option(None, min=1, help="只使用指定的热点雷达素材。"),
    target_platform: Annotated[
        TargetPlatform,
        typer.Option(
            help="选择单平台定向生成目标（如 xhs_cards / xhs_spark / wechat / douyin / zhihu / toutiao）。"
        ),
    ] = "auto",
):
    """执行采集、选材、撰稿、渲染、打包和投递。"""
    execute_pipeline(
        mode,
        topic,
        dry_run,
        mock_llm,
        live_sources,
        idea_id=idea_id,
        radar_id=radar_id,
        target_platform=target_platform,
    )


def move_issue_files(source: Path, destination: Path) -> None:
    """换版、移入回收目录时只移动本期产物，留下 versions 和用户自己的文件。"""
    for name in (
        "cards",
        "wechat",
        "illustrations",
        "draft.json",
        "sources.json",
        "article.md",
        "xhs_post.txt",
        "publish.zip",
        "email_preview.html",
    ):
        if (source / name).exists():
            destination.mkdir(parents=True, exist_ok=True)
            (source / name).rename(destination / name)


def execute_pipeline(
    mode: str,
    topic: str,
    dry_run: bool,
    mock_llm: bool,
    live_sources: bool,
    style_override: OutputStyle | None = None,
    report: Callable[[str, str], None] | None = None,
    idea_id: int | None = None,
    structure: str = "",
    prior: dict | None = None,
    radar_id: int | None = None,
    target_platform: TargetPlatform = "auto",
) -> str:
    """CLI 和本地工作台共用一个流程。模板覆盖只作用于本次生成。"""

    def progress(stage: str, message: str):
        if report:
            report(stage, message)
        else:
            typer.echo(message)

    load_dotenv(Path(".env"))
    if radar_id is not None and idea_id is not None:
        raise ValueError("一次只能指定一条雷达素材或一个选题。")
    if target_platform == "xhs_spark":
        mode = "spark"
    elif target_platform != "auto" and mode == "spark":
        mode = "auto"
        style_override = None
    if radar_id is not None and mode != "spark":
        mode = "hot"
    if mode == "spark":
        style_override = "viral_quote"
    elif style_override == "viral_quote":
        raise ValueError("请切换到共鸣大字报模式后使用单图模板")
    if not DB.exists() or not (CONFIG / "direction.yaml").exists():
        raise RuntimeError("请在项目根目录先执行 pipeline init")
    config = Direction.model_validate(
        yaml.safe_load((CONFIG / "direction.yaml").read_text("utf-8"))
    )
    idea = None
    if idea_id is not None:
        init_ideas()
        selections = read_ideas(idea_id)
        if not selections:
            raise ValueError("选题不存在，请回到选题库重新挑选。")
        idea = selections[0]
    elif mode == "idea":
        old = (prior or {}).get("idea") or {}
        choices = []
        for candidate in read_ideas():
            material = " ".join(
                (candidate.title, candidate.summary, candidate.question, *candidate.tags)
            )
            if candidate.id == old.get("id") or any(
                word.casefold() in material.casefold() for word in config.banned_topics
            ):
                continue
            score = relevance(material, topic, [])[0]
            choices.append(((score, candidate.kind == old.get("kind")), candidate))
        if not choices:
            raise ValueError("没有其他可用选题，请补充题材或更换模式。")
        best = max(key for key, _ in choices)
        if topic.strip() and not best[0]:
            raise ValueError("题库未找到匹配的新素材，请换个关键词、从题库挑选或留空自动选择。")
        idea = random.choice([candidate for key, candidate in choices if key == best])
    topic = topic.strip() or (
        idea.title if idea else "" if structure or radar_id is not None else config.manual_topic
    )
    if len(topic) > 100:
        raise ValueError("选题最多 100 字")
    now = datetime.now(TZ)
    day = now.date().isoformat()
    output = Path("outputs") / day
    with closing(connect(DB)) as db:
        spark_index = 0
        if mode == "spark":
            state = db.execute("SELECT generated FROM spark_rotation WHERE id=1").fetchone()
            spark_index = state[0] % len(ANGLES) if state else 0
        radar = None
        if radar_id is not None:
            radar = get_radar_item(db, radar_id)
            if radar is None:
                raise ValueError("雷达素材已删除或不存在，请重新选择。")
            topic = topic or radar["title"][:100].rstrip()
            material = " ".join(
                (topic, radar["title"], radar["summary"], radar["content"], *radar["top_comments"])
            ).casefold()
            if any(word.casefold() in material for word in config.banned_topics):
                raise ValueError("雷达素材包含禁用话题，请更换素材。")
            progress("collect", f"热点雷达 #{radar_id} · {radar['source_name']} · 仅使用此条素材")
            chosen, item = mode, None
            candidates = [
                News(
                    title=radar["title"],
                    source=radar["source_name"],
                    url=radar["url"] or "http://127.0.0.1:8000/#radar",
                    summary=radar["summary"],
                    published_at=radar["published_at"] or "",
                )
            ]
            style = style_override or (
                config.style_by_mode["hot"] if config.style == "auto" else config.style
            )
        elif idea:
            progress("collect", f"使用选题库 #{idea.id}《{idea.title}》，跳过资讯采集和语料抽选")
            material = " ".join(
                (topic, idea.title, idea.summary, idea.question, *idea.tags)
            ).casefold()
            if any(word.casefold() in material for word in config.banned_topics):
                raise ValueError("选题内容包含禁用话题，请调整选题或方向配置")
            chosen, candidates, item = "spark" if mode == "spark" else "idea", [], None
            style = style_override or idea.style
        else:
            progress(
                "collect",
                "正在读取离线素材并选题"
                if mock_llm and not live_sources
                else "正在采集资讯、去重并选题",
            )
            chosen, candidates, item = select_material(
                db,
                config,
                mode,
                topic,
                now.isoweekday(),
                mock_llm,
                live_sources,
                log=lambda message: progress("collect", message),
                prior=prior,
                spark_index=spark_index,
            )
            style = style_override or (
                config.style_by_mode[chosen] if config.style == "auto" else config.style
            )
        progress(
            "generate",
            f"日期 {day} · 模式 {chosen} · 模板 {style} · {'模拟稿' if mock_llm else '模型生成'}",
        )
        if chosen == "spark":
            progress("generate", f"本期切入公式 · {tuple(ANGLES)[spark_index]}")
        if target_platform != "auto":
            progress(
                "generate",
                f"单平台定向生成 · {matrix.TARGET_LABELS[target_platform]}（仅生成所选平台）",
            )
        elif radar:
            progress("generate", "跨平台二创 · 同步生成多平台文案")
        draft = (
            mock_draft(
                chosen,
                topic,
                candidates,
                item,
                idea,
                structure=structure,
                spark_index=spark_index,
                radar=radar,
                target_platform=target_platform,
            )
            if mock_llm
            else generate_draft(
                config,
                day,
                chosen,
                topic,
                candidates,
                item,
                idea,
                structure=structure,
                spark_index=spark_index,
                radar=radar,
                target_platform=target_platform,
            )
        )
        if not mock_llm and os.getenv("LLM_POLISH", "on").lower() != "off":
            progress("generate", "毒舌主编去 AI 味二轮精修中...")
            draft = polish_draft(draft, config, radar=radar, target_platform=target_platform)
        content = draft.model_dump_json().casefold()
        if chosen == "spark":
            content = content.replace("==", "")
        if any(word.casefold() in content for word in config.banned_topics):
            raise ValueError("稿件中出现禁用话题，投递已取消")
        selected = [candidates[i - 1] for i in draft.brief.news_ids]
        output.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output, prefix=".building-") as work:
            staging = Path(work)
            progress("render", f"正在排版《{draft.brief.topic}》的 {len(draft.cards)} 张卡片")
            cards = render_cards(
                draft.cards, style, staging / "cards", day, config.brand, config.font
            )
            if target_platform == "wechat":
                progress("render", "正在制作公众号头条与分享封面")
                wechat_package(
                    draft.article.titles[0],
                    style,
                    staging / "wechat",
                    day,
                    config.brand,
                    config.font,
                )
            if config.generate_images and not mock_llm and chosen != "spark":
                progress("render", "正在生成附加插图")
                illustrate(draft.image_prompts, staging / "illustrations")
            progress("package", "正在整理长文、笔记、缩略图和 ZIP 附件")
            package = build_package(
                staging, draft, cards, day, config.direction, selected, item, mock_llm, idea
            )
            (staging / "draft.json").write_text(draft.model_dump_json(indent=2), encoding="utf-8")
            sources = {
                "day": day,
                "direction": config.direction,
                "brand": config.brand,
                "font": config.font,
                "style": style,
                "mock": mock_llm,
                "dry_run": dry_run,
                "news": [
                    {"id": i, **n.model_dump()} for i, n in zip(draft.brief.news_ids, selected)
                ],
                "vault": item.model_dump() if item else None,
                "idea": idea.model_dump() if idea else None,
            }
            if structure:
                sources["structure_reference"] = structure
            if radar:
                sources["radar"] = {
                    key: radar[key]
                    for key in (
                        "id",
                        "platform",
                        "title",
                        "url",
                        "source_name",
                        "published_at",
                        "heat",
                    )
                }
            if target_platform != "auto" or draft.extra_platforms:
                sources["target_platform"] = target_platform
            if chosen == "spark":
                sources["spark_formula"] = tuple(ANGLES)[spark_index]
            (staging / "sources.json").write_text(
                json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            # 完整生成后再替换当日版本，保留早先的稿件，避免混入上一次多出的卡片。
            previous = output / "versions" / now.strftime("%H%M%S-%f")
            move_issue_files(output, previous)
            if previous.is_dir():
                move_metrics(db, day, f"{day}~{previous.name}")
            for path in staging.iterdir():
                path.rename(output / path.name)
        if radar:
            with db:
                db.execute("UPDATE radar_items SET status='used' WHERE id=?", (radar_id,))
        if chosen == "spark":
            with db:
                db.execute(
                    "INSERT INTO spark_rotation VALUES (1, 1) ON CONFLICT(id) DO UPDATE SET generated = generated + 1"
                )
        package.archive = output / package.archive.name
        progress(
            "package",
            f"《{draft.brief.topic}》 · {len(cards)} 张卡片 · {output / 'email_preview.html'}",
        )
        if dry_run:
            progress(
                "done",
                "预演完成，雷达素材已标为已用，未发邮件。"
                if radar
                else "预演完成，未发邮件，未消耗语料或标记报道。",
            )
            return day
        progress("mail", "正在投递审稿邮件")
        send_mail(package)
        if not mock_llm and not radar:
            mark_used(db, selected, item)
        progress("done", "邮件服务已接受审稿包。")
        return day


@app.command()
def radar_daily():
    """按热点雷达当前勾选采集一次，只更新本地素材库。"""
    load_dotenv(Path(".env"))
    with closing(connect(DB)) as db, db:
        names = daily_source_names(db)
        if names == []:
            typer.echo("每日采集已暂停。")
            return
        config = Sources.model_validate(
            yaml.safe_load((CONFIG / "sources.yaml").read_text("utf-8"))
        )
        reports = collect_reports(config, names, radar_preferences(db))
        added, _ = save_reports(db, reports)
    if not reports:
        typer.echo("没有匹配的来源，请在热点雷达中重新勾选。")
        return
    for report in reports:
        result = report.error or f"{len(report.items)} 条"
        typer.echo(f"{report.source.name} · {result}")
    success = sum(report.error is None for report in reports)
    typer.echo(f"热点雷达 · 成功 {success}/{len(reports)} 个来源 · 新增 {added} 条")
    if not success:
        raise typer.Exit(1)


@app.command()
def skills_daily(
    collect_only: Annotated[
        bool, typer.Option("--collect-only", help="本次只收录，不调用模型。")
    ] = False,
):
    """更新爆款样本，按照各平台在「爆款学习」中的设置学习。"""
    from .skill_daily import PLATFORMS, run_daily

    load_dotenv(Path(".env"))
    day = datetime.now(TZ).date()
    failed = False
    with closing(connect(DB)) as db, httpx.Client(timeout=12, follow_redirects=True) as client:
        for platform in PLATFORMS:
            result = run_daily(db, client, platform, day, collect_only)
            if result is None:
                typer.echo(f"{platform} · 已暂停")
                continue
            typer.echo(
                f"{platform} · 新增 {result['added']} · 更新 {result['updated']} · "
                f"重复 {result['duplicates']} · {result['message']}"
            )
            failed |= bool(result["failed"])
    if failed:
        raise typer.Exit(1)


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", help="监听地址，默认只允许本机访问。"),
    port: int = typer.Option(8000, min=1, max=65535, help="服务端口。"),
):
    """启动本地编辑工作台和 API。"""
    import uvicorn

    if not DB.exists() or not all(
        (CONFIG / f"{name}.yaml").exists() for name in ("direction", "sources")
    ):
        init(seed=True)
    elif not (CONFIG / "sensitive_words.yaml").exists():
        shutil.copyfile(DEFAULTS / "sensitive_words.yaml", CONFIG / "sensitive_words.yaml")
    init_ideas()
    if not Path("frontend/dist/index.html").exists():
        typer.echo(
            "未检测到前端构建，可在 frontend 下执行 npm ci && npm run build 后重启，或用 npm run dev。"
        )
    uvicorn.run("pipeline.web.app:app", host=host, port=port)


def main():
    logging.basicConfig(format="%(levelname)s %(message)s")
    try:
        app()
    except ValidationError as exc:
        for error in exc.errors(include_input=False):
            typer.echo(f"校验失败 {'.'.join(map(str, error['loc']))} · {error['msg']}", err=True)
        raise SystemExit(1) from None
    except (
        ValueError,
        RuntimeError,
        OSError,
        yaml.YAMLError,
        sqlite3.Error,
        SMTPException,
        httpx.HTTPError,
        OpenAIError,
        BrowserError,
    ) as exc:
        typer.echo(f"执行失败 · {exc}", err=True)
        raise SystemExit(1) from None
