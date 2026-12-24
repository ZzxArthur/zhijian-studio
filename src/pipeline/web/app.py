"""单用户本地工作台。后台任务使用和命令行相同的同步流水线。"""

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Literal, get_args
from uuid import uuid4

import httpx
import yaml
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAIError
from playwright.sync_api import Error as BrowserError
from pydantic import Field, ValidationError

from ..cli import execute_pipeline
from ..generation import idea_cards, structure_reference
from ..growth import lifespan
from ..ideas import read_ideas
from ..mailer import mail_recipient
from ..models import (
    Card,
    Direction,
    DraftMode,
    OutputStyle,
    SparkCard,
    StrictModel,
    Style,
    TargetPlatform,
)
from ..photos import PHOTO_STYLES, list_photos, pick_single_photo_uri
from ..render import templates
from ..storage import TZ
from . import archive, config, ideas, llm_config, metrics, photos, radar, skills, vault

load_dotenv(Path(".env"))
app = FastAPI(title="纸间编辑室", docs_url="/api/docs", redoc_url=None, lifespan=lifespan)


def extension_cors(app):
    """浏览器扩展仅可向两类收录接口跨域写入。"""
    origin = r"(?:chrome|edge)-extension://[a-p]{32}"
    readonly = CORSMiddleware(app, allow_origin_regex=origin, allow_methods=["GET", "HEAD"])
    ingest = CORSMiddleware(app, allow_origin_regex=origin, allow_methods=["POST"])

    async def route(scope, receive, send):
        writable = scope.get("path") in ("/api/radar/ingest", "/api/skills/samples/import")
        handler = ingest if writable else readonly
        await handler(scope, receive, send)

    return route


app.add_middleware(extension_cors)
app.include_router(radar.router)
app.include_router(skills.router)
app.include_router(archive.router)
app.include_router(config.router)
app.include_router(llm_config.router)
app.include_router(vault.router)
app.include_router(ideas.router)
app.include_router(metrics.router)
app.include_router(photos.router)


def error_message(exc: Exception) -> str:
    if isinstance(exc, (RequestValidationError, ValidationError)):
        issue = exc.errors()[0]
        field = ".".join(map(str, issue["loc"]))
        message = issue["msg"].removeprefix("Value error, ")
        return f"请检查 {field}，{message}" if field else message
    if isinstance(exc, OpenAIError):
        return f"模型请求失败（{type(exc).__name__}），请核对接口、模型名称、额度和网络。"
    if isinstance(exc, BrowserError):
        return "卡片渲染出错，请检查 Playwright 的 Chromium 安装和中文字体。"
    if isinstance(exc, yaml.YAMLError):
        return "YAML 无法解析，请检查缩进和标点。"
    if isinstance(exc, httpx.HTTPError):
        return f"网络请求失败（{type(exc).__name__}），请检查服务配置。"
    return str(exc) or "任务失败，请查看本地服务日志。"


@app.exception_handler(RequestValidationError)
@app.exception_handler(ValueError)
@app.exception_handler(yaml.YAMLError)
@app.exception_handler(RuntimeError)
@app.exception_handler(OpenAIError)
@app.exception_handler(sqlite3.Error)
@app.exception_handler(httpx.HTTPError)
@app.exception_handler(BrowserError)
@app.exception_handler(OSError)
async def request_error(request: Request, exc: Exception):
    status = 422 if isinstance(exc, (RequestValidationError, ValueError, yaml.YAMLError, OpenAIError)) else 500
    return JSONResponse({"detail": error_message(exc)}, status_code=status)


class RunOptions(StrictModel):
    mode: DraftMode | Literal["auto"] = "auto"
    radar_id: int | None = Field(default=None, gt=0)
    target_platform: TargetPlatform = "auto"
    reuse_id: str | None = None
    idea_id: int | None = Field(default=None, gt=0)
    topic: str = Field(default="", max_length=100)
    dry_run: bool = True
    mock_llm: bool = True
    live_sources: bool = False
    style: OutputStyle | Literal["auto"] = "auto"


class Job(StrictModel):
    id: str
    radar_id: int | None = None
    target_platform: TargetPlatform = "auto"
    status: Literal["running", "success", "failed"] = "running"
    stage: str = "collect"
    logs: list[str] = Field(default_factory=list)
    output_id: str | None = None


current: Job | None = None


def run_job(job: Job, options: RunOptions):
    def report(stage: str, message: str):
        job.stage = stage
        job.logs.append(f"{datetime.now(TZ):%H:%M:%S}  {message}")

    try:
        structure = ""
        prior = None
        if options.reuse_id:
            previous, prior = archive.read_issue(archive.issue_folder(options.reuse_id))
            structure = structure_reference(previous)
            if "mode" not in options.model_fields_set:
                options.mode = previous.brief.mode
            if "style" not in options.model_fields_set and options.mode == previous.brief.mode:
                options.style = prior["style"]
            report("collect", f"复用 {options.reuse_id} 的写法 · {structure}")
        job.output_id = execute_pipeline(
            options.mode,
            options.topic,
            options.dry_run,
            options.mock_llm,
            options.live_sources,
            style_override=None if options.style == "auto" else options.style,
            report=report,
            idea_id=options.idea_id,
            structure=structure,
            prior=prior,
            radar_id=options.radar_id,
            target_platform=options.target_platform,
        )
        job.status = "success"
    except Exception as exc:  # noqa: BLE001 - 任务边界必须将异常转换成可轮询的终态
        # 后台线程的异常需要通过轮询反馈给用户。
        report(job.stage, error_message(exc))
        job.status = "failed"


@app.post("/api/run", status_code=202)
async def start(options: RunOptions, tasks: BackgroundTasks) -> Job:
    global current
    if current and current.status == "running":
        raise HTTPException(409, "已有任务运行中，可在今日工作台查看进度。")
    if options.reuse_id:
        archive.issue_folder(options.reuse_id)
    current = Job(
        id=uuid4().hex, radar_id=options.radar_id, target_platform=options.target_platform
    )
    tasks.add_task(run_job, current, options)
    return current


@app.get("/api/jobs/{job_id}")
async def job_status(job_id: str) -> Job | None:
    if job_id != "latest" and (not current or current.id != job_id):
        raise HTTPException(404, "任务已结束或服务已重启，请刷新工作台。")
    return current


@app.get("/api/studio")
def studio():
    files = templates.list_templates()
    llm = llm_config.current_llm_public()
    return {
        "day": datetime.now(TZ).date().isoformat(),
        "styles": [s for s in get_args(Style) if f"{s}.html" in files],
        "spark_style": "viral_quote",
        "recipient": mail_recipient(),
        "extension_path": str((Path.cwd() / "extension").resolve()),
        "photo_count": list_photos()["total"],
        "llm_provider": llm["provider"],
        "llm_model": llm["model"],
        "has_llm_key": llm["has_api_key"],
        "llm_reasoning_effort": llm["reasoning_effort"],
        "llm_max_tokens": llm["max_tokens"],
    }


@app.get("/api/templates/{style}", response_class=HTMLResponse)
def preview(
    style: OutputStyle,
    kind: Literal["cover", "body", "ending"] = "cover",
    idea_id: int | None = None,
    issue_id: str | None = None,
):
    """用导出时的模板预览排版，不启动 Chromium 或写入归档。"""
    sources = {}
    if style == "viral_quote" and kind != "cover":
        raise HTTPException(422, "共鸣大字报仅有一张封面。")
    if issue_id:
        draft, sources = archive.read_issue(archive.issue_folder(issue_id))
        if (style == "viral_quote") != (draft.brief.mode == "spark"):
            raise HTTPException(422, "单图和多页稿件请使用各自的模板。")
        cards = draft.cards
    elif style == "viral_quote":
        cards = [
            SparkCard(
                kind="cover",
                title="原来放假前一晚比放假还快乐",
                body="原来==放假前一晚==比放假还快乐",
                color="#FFFCE0",
            )
        ]
    elif idea_id is not None:
        items = read_ideas(idea_id)
        if not items:
            raise HTTPException(404, "没有找到指定选题。")
        idea = items[0]
        cards = idea_cards(idea, idea.title)
    else:
        cards = []
    if cards:
        card = next(c for c in cards if c.kind == kind)
        total = len(cards)
    else:
        title, body = {
            "cover": ("最后一家冲印店", "在手机相册里，我们还会等一张照片吗？"),
            "body": ("一卷就三十六张", "快门按到第三十五次，剩下一张，你会留给谁？"),
            "ending": ("给明天留一张", "最近一次把照片洗出来，是什么时候？"),
        }[kind]
        card = Card(kind=kind, title=title, body=body)
        total = 5
    if "brand" not in sources or "font" not in sources:
        direction = Direction.model_validate(
            yaml.safe_load(Path("config/direction.yaml").read_text("utf-8"))
        )
        sources.setdefault("brand", direction.brand)
        sources.setdefault("font", direction.font)
    photo_uri = (
        pick_single_photo_uri(f"{card.title} {card.body}") if style in PHOTO_STYLES else ""
    )
    return templates.get_template(f"{style}.html").render(
        card=card,
        number={"cover": 1, "body": 2, "ending": total}[kind],
        total=total,
        day=sources.get("day") or datetime.now(TZ).date().isoformat(),
        brand=sources["brand"],
        font=sources["font"],
        photo_uri=photo_uri,
    )


Path("data/photos").mkdir(parents=True, exist_ok=True)
app.mount("/photos", StaticFiles(directory="data/photos", check_dir=False), name="photos")
app.mount("/outputs", StaticFiles(directory="outputs", check_dir=False), name="outputs")
if Path("frontend/dist/index.html").is_file():
    app.mount("/", StaticFiles(directory="frontend/dist", html=True), name="studio")
else:

    @app.get("/")
    def unbuilt():
        return {
            "message": "前端尚未构建。请在 frontend 执行 npm ci && npm run build 并重启服务。",
            "docs": "/api/docs",
        }
