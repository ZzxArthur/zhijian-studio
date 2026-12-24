"""在工作目录内查看、验证和更新现有编辑配置。"""

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ValidationError

from ..benchmarks import Benchmarks
from ..collectors import Sources
from ..models import Direction
from ..sensitive import SensitiveWords

router = APIRouter(prefix="/api/config", tags=["编辑配置"])
ConfigName = Literal["direction", "sources", "sensitive_words", "benchmarks"]


class YamlEdit(BaseModel):
    yaml: str


class ScanInput(BaseModel):
    fields: dict[str, str]


def read_config(name: ConfigName) -> YamlEdit:
    path = Path("config") / f"{name}.yaml"
    if not path.is_file():
        raise HTTPException(404, f"缺少 {path}，请先运行 pipeline init。")
    return YamlEdit(yaml=path.read_text(encoding="utf-8"))


def parse_config(name: ConfigName, edit: YamlEdit):
    model = {
        "direction": Direction,
        "sources": Sources,
        "sensitive_words": SensitiveWords,
        "benchmarks": Benchmarks,
    }[name]
    try:
        return model.model_validate(yaml.safe_load(edit.yaml))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f"第 {mark.line + 1} 行第 {mark.column + 1} 列" if mark else ""
        raise HTTPException(422, f"YAML 语法错误，请检查{where}的缩进、引号和括号。") from exc
    except ValidationError as exc:
        messages = []
        for item in exc.errors(include_input=False):
            field = ".".join(map(str, item["loc"])) or name
            message = item["msg"].removeprefix("Value error, ")
            if item["type"].startswith("url_"):
                message = "请填写完整的 http 或 https 地址"
            elif item["type"] == "string_too_short":
                message = "此项不能为空"
            elif item["type"] == "extra_forbidden":
                message = "不支持此配置字段"
            messages.append(f"{field} · {message}")
        raise HTTPException(422, "配置校验失败，" + "；".join(messages)) from exc


@router.post("/sensitive_words/scan")
def scan_fields(request: ScanInput):
    words = parse_config("sensitive_words", read_config("sensitive_words"))
    return words.scan(request.fields)


@router.get("/{name}")
def get_config(name: ConfigName):
    return validate_config(name, read_config(name))


@router.post("/{name}/validate")
def validate_config(name: ConfigName, edit: YamlEdit):
    data = parse_config(name, edit)
    return {"yaml": edit.yaml, "data": data.model_dump(mode="json")}


@router.put("/{name}")
def save_config(name: ConfigName, edit: YamlEdit):
    result = validate_config(name, edit)
    path = Path("config") / f"{name}.yaml"
    with TemporaryDirectory(dir=path.parent, prefix=".edit-") as tmp:
        staged = Path(tmp) / path.name
        staged.write_text(edit.yaml, encoding="utf-8")
        staged.replace(path)
    return result
