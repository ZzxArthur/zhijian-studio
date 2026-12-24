import pytest


@pytest.fixture(autouse=True)
def offline_growth(monkeypatch):
    """工作台测试不得使用本机 .env 的自动扩库开关。"""
    monkeypatch.setenv("IDEAS_DAILY_AI", "0")
