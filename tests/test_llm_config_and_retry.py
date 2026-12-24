import json
import os
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from pipeline.generation import request_json
from pipeline.web.llm_config import router


def test_request_json_retries_when_reasoning_exhausts_max_tokens():
    calls = []

    def respond(client, request, **kwargs):
        body = json.loads(request.content)
        calls.append(body)
        if len(calls) == 1:
            return httpx.Response(
                200,
                request=request,
                json={
                    "id": "r1",
                    "model": "deepseek-flash",
                    "object": "chat.completion",
                    "created": 1,
                    "choices": [
                        {
                            "index": 0,
                            "finish_reason": "length",
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "reasoning_content": "thinking..." * 200,
                            },
                        }
                    ],
                },
            )
        return httpx.Response(
            200,
            request=request,
            json={
                "id": "r2",
                "model": "deepseek-flash",
                "object": "chat.completion",
                "created": 2,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": '{"ok": true}'},
                    }
                ],
            },
        )

    env = {
        "LLM_BASE_URL": "https://example.org/v1",
        "LLM_MODEL": "deepseek-flash",
        "LLM_API_KEY": "sk-test",
        "LLM_REASONING_EFFORT": "medium",
        "LLM_MAX_TOKENS": "8192",
    }
    with patch.dict(os.environ, env, clear=True), patch.object(httpx.Client, "send", respond):
        res = request_json("sys", {"k": "v"}, {"type": "object"})
    assert res == {"ok": True}
    assert len(calls) == 2
    assert calls[0]["max_tokens"] == 8192 and calls[0]["reasoning_effort"] == "medium"
    assert calls[1]["max_tokens"] == 16384 and calls[1]["reasoning_effort"] == "low"


def test_request_json_reports_clear_token_exhaustion_error():
    def respond(client, request, **kwargs):
        return httpx.Response(
            200,
            request=request,
            json={
                "id": "r-fail",
                "model": "deepseek-flash",
                "object": "chat.completion",
                "created": 1,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "length",
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "reasoning_content": "long reasoning",
                        },
                    }
                ],
            },
        )

    env = {
        "LLM_BASE_URL": "https://example.org/v1",
        "LLM_MODEL": "deepseek-flash",
        "LLM_API_KEY": "sk-test",
        "LLM_REASONING_EFFORT": "medium",
        "LLM_MAX_TOKENS": "8192",
    }
    with patch.dict(os.environ, env, clear=True), patch.object(httpx.Client, "send", respond):
        with pytest.raises(ValueError, match="模型思考耗尽了输出额度"):
            request_json("sys", {"k": "v"}, {"type": "object"})


def test_llm_config_env_roundtrip_preserves_other_vars(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# 注释保留\nLLM_BASE_URL=https://api.deepseek.com/v1\nLLM_API_KEY=sk-1234567890abcd\n"
        "LLM_MODEL=deepseek-flash\nMAIL_TO=user@example.com\n",
        encoding="utf-8",
    )
    for k in (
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
    ):
        monkeypatch.delenv(k, raising=False)

    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    got = client.get("/api/llm")
    assert got.status_code == 200
    assert got.json()["settings"]["api_key"] == ""
    assert got.json()["settings"]["api_key_masked"] == "sk-12...abcd"
    assert got.json()["settings"]["provider"] == "deepseek"

    saved = client.put(
        "/api/llm",
        json={
            "base_url": "https://api.openai.com/v1",
            "api_key": "",
            "model": "gpt-4.1",
            "reasoning_effort": "low",
            "max_tokens": 16384,
            "json_mode": True,
            "polish": False,
        },
    )
    assert saved.status_code == 200
    assert saved.json()["settings"]["provider"] == "openai"
    assert saved.json()["settings"]["has_api_key"] is True
    assert os.environ["LLM_MODEL"] == "gpt-4.1"
    assert os.environ["LLM_MAX_TOKENS"] == "16384"
    text = env_file.read_text(encoding="utf-8")
    assert "# 注释保留" in text
    assert "MAIL_TO=user@example.com" in text
    assert "LLM_API_KEY=sk-1234567890abcd" in text
    assert "LLM_MODEL=gpt-4.1" in text
