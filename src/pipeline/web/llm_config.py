"""网页端模型与 API 配置读写（同步落盘 .env 并即时更新进程环境变量，无需重启服务）。"""

import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from dotenv import dotenv_values
from fastapi import APIRouter
from openai import OpenAI
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/llm", tags=["模型与 API 配置"])

ENV_PATH = Path(".env")

PROVIDERS = {
    "deepseek": {
        "label": "DeepSeek 官方",
        "base_url": "https://api.deepseek.com/v1",
        "models": ["deepseek-flash", "deepseek-v4-pro", "deepseek-chat", "deepseek-reasoner"],
    },
    "openai": {
        "label": "OpenAI / ChatGPT",
        "base_url": "https://api.openai.com/v1",
        "models": ["gpt-4.1", "gpt-4.1-mini", "gpt-4o", "o4-mini"],
    },
    "custom": {
        "label": "自定义 OpenAI 兼容接口",
        "base_url": "",
        "models": [],
    },
}

IMAGE_MODELS = ["gpt-image-1", "gpt-image-1-mini", "dall-e-3"]


def mask_key(value: str) -> str:
    s = (value or "").strip()
    if not s:
        return ""
    if len(s) <= 10:
        return "*" * len(s)
    return f"{s[:5]}...{s[-4:]}"


def infer_provider(base_url: str) -> Literal["deepseek", "openai", "custom"]:
    u = (base_url or "").strip().lower()
    if "deepseek.com" in u:
        return "deepseek"
    if not u or "api.openai.com" in u:
        return "openai"
    return "custom"


def _read_effective_env(env_path: Path = ENV_PATH) -> dict[str, str]:
    file_vals = {
        k: str(v) for k, v in (dotenv_values(env_path) if env_path.is_file() else {}).items() if v is not None
    }
    keys = (
        "LLM_BASE_URL",
        "LLM_API_KEY",
        "LLM_MODEL",
        "LLM_REASONING_EFFORT",
        "LLM_MAX_TOKENS",
        "LLM_JSON_MODE",
        "LLM_POLISH",
        "IMAGE_BASE_URL",
        "IMAGE_API_KEY",
        "IMAGE_MODEL",
    )
    out: dict[str, str] = {}
    for k in keys:
        out[k] = os.getenv(k) if os.getenv(k) is not None else file_vals.get(k, "")
    return out


def current_llm_public(env_path: Path = ENV_PATH) -> dict:
    vals = _read_effective_env(env_path)
    base_url = vals["LLM_BASE_URL"].strip() or "https://api.openai.com/v1"
    raw_max = vals["LLM_MAX_TOKENS"].strip()
    max_tokens = int(raw_max) if raw_max.isdigit() and int(raw_max) > 0 else 16384
    effort = vals["LLM_REASONING_EFFORT"].strip().lower()
    if effort not in ("", "low", "medium", "high"):
        effort = ""
    return {
        "provider": infer_provider(base_url),
        "base_url": base_url,
        "api_key": "",
        "api_key_masked": mask_key(vals["LLM_API_KEY"]),
        "has_api_key": bool(vals["LLM_API_KEY"].strip()),
        "model": vals["LLM_MODEL"].strip(),
        "reasoning_effort": effort,
        "max_tokens": max_tokens,
        "json_mode": vals["LLM_JSON_MODE"].strip().lower() != "off",
        "polish": vals["LLM_POLISH"].strip().lower() not in ("off", "0", "false"),
        "image_base_url": vals["IMAGE_BASE_URL"].strip(),
        "image_api_key": "",
        "image_api_key_masked": mask_key(vals["IMAGE_API_KEY"]),
        "has_image_api_key": bool(vals["IMAGE_API_KEY"].strip()),
        "image_model": vals["IMAGE_MODEL"].strip(),
    }


def _format_env_value(val: str) -> str:
    s = str(val).replace("\r", "").replace("\n", "")
    if any(ch in s for ch in (" ", "#", '"', "'", "\t")):
        escaped = s.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return s


def write_env_updates(updates: dict[str, str], env_path: Path = ENV_PATH) -> None:
    """原子更新 .env 中指定键，完整保留注释和其余邮件/系统配置，并同步写入 os.environ。"""
    existing_lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.is_file() else []
    remaining = dict(updates)
    out_lines: list[str] = []
    key_re = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=")

    for line in existing_lines:
        m = key_re.match(line)
        if m and m.group(1) in remaining:
            key = m.group(1)
            out_lines.append(f"{key}={_format_env_value(remaining.pop(key))}")
        else:
            out_lines.append(line)

    for key, val in remaining.items():
        out_lines.append(f"{key}={_format_env_value(val)}")

    text = "\n".join(out_lines) + "\n"
    env_path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=env_path.parent, prefix=".env-edit-") as tmp:
        staged = Path(tmp) / env_path.name
        staged.write_text(text, encoding="utf-8")
        staged.replace(env_path)

    for key, val in updates.items():
        os.environ[key] = val


class LlmSettingsUpdate(BaseModel):
    base_url: str = Field(min_length=1, max_length=300)
    api_key: str = ""
    model: str = Field(min_length=1, max_length=120)
    reasoning_effort: Literal["", "low", "medium", "high"] = "low"
    max_tokens: int = Field(default=16384, ge=1024, le=65536)
    json_mode: bool = True
    polish: bool = False
    image_base_url: str = ""
    image_api_key: str = ""
    image_model: str = ""


class LlmTestReq(BaseModel):
    base_url: str
    api_key: str = ""
    model: str
    reasoning_effort: str = ""


class LlmModelsReq(BaseModel):
    base_url: str
    api_key: str = ""


@router.get("")
def get_llm_settings():
    return {
        "settings": current_llm_public(),
        "presets": {
            "providers": PROVIDERS,
            "image_models": IMAGE_MODELS,
        },
    }


@router.put("")
def save_llm_settings(body: LlmSettingsUpdate):
    url = body.base_url.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        raise ValueError("API Base URL 必须以 http:// 或 https:// 开头")

    current = _read_effective_env()
    if body.api_key == "__CLEAR__":
        next_key = ""
    elif body.api_key.strip():
        next_key = body.api_key.strip()
    else:
        next_key = current["LLM_API_KEY"]

    if body.image_api_key == "__CLEAR__":
        next_img_key = ""
    elif body.image_api_key.strip():
        next_img_key = body.image_api_key.strip()
    else:
        next_img_key = current["IMAGE_API_KEY"]

    updates = {
        "LLM_BASE_URL": url,
        "LLM_API_KEY": next_key,
        "LLM_MODEL": body.model.strip(),
        "LLM_REASONING_EFFORT": body.reasoning_effort,
        "LLM_MAX_TOKENS": str(body.max_tokens),
        "LLM_JSON_MODE": "on" if body.json_mode else "off",
        "LLM_POLISH": "on" if body.polish else "off",
        "IMAGE_BASE_URL": body.image_base_url.strip(),
        "IMAGE_API_KEY": next_img_key,
        "IMAGE_MODEL": body.image_model.strip(),
    }
    write_env_updates(updates)
    return {"settings": current_llm_public()}


@router.post("/test")
def test_llm_connection(body: LlmTestReq):
    current = _read_effective_env()
    api_key = body.api_key.strip() or current["LLM_API_KEY"].strip()
    if not api_key:
        raise ValueError("请先填写 API Key 再测试连通性")
    model = body.model.strip()
    if not model:
        raise ValueError("请先选择或填写模型名称")
    base_url = body.base_url.strip() or "https://api.openai.com/v1"
    options: dict = {"max_tokens": 128}
    effort = body.reasoning_effort.strip().lower()
    if effort in ("low", "medium", "high"):
        options["reasoning_effort"] = effort
    with OpenAI(api_key=api_key, base_url=base_url, timeout=30, max_retries=0) as client:
        res = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "只回复 OK 两个字母"}],
            **options,
        )
    reply = (res.choices[0].message.content or "").strip() if res.choices else ""
    return {"ok": True, "model": res.model or model, "reply": reply or "OK"}


@router.post("/models")
def fetch_remote_models(body: LlmModelsReq):
    current = _read_effective_env()
    api_key = body.api_key.strip() or current["LLM_API_KEY"].strip()
    if not api_key:
        raise ValueError("请先填写 API Key 再拉取可用模型列表")
    base_url = body.base_url.strip() or "https://api.openai.com/v1"
    with OpenAI(api_key=api_key, base_url=base_url, timeout=20, max_retries=0) as client:
        models = client.models.list()
    ids = sorted({m.id for m in models.data if getattr(m, "id", None)})
    return {"models": ids}
