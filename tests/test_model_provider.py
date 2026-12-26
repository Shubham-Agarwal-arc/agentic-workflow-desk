import sys
import types

import pytest

from src import model_provider


def test_unknown_model_provider_fails_closed(monkeypatch):
    monkeypatch.setenv("MODEL_PROVIDER", "unrecognized")
    with pytest.raises(RuntimeError, match="MODEL_PROVIDER"):
        model_provider.create_chat_model()


def test_remote_model_requires_https_in_production(monkeypatch):
    monkeypatch.setenv("MODEL_PROVIDER", "openai-compatible")
    monkeypatch.setenv("MODEL_BASE_URL", "http://model.example/v1")
    monkeypatch.setenv("MODEL_NAME", "tool-model")
    monkeypatch.setenv("MODEL_API_KEY", "test-only")
    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(RuntimeError, match="HTTPS"):
        model_provider.create_chat_model()


def test_remote_model_factory_uses_runtime_secret(monkeypatch):
    calls = {}
    class FakeChatOpenAI:
        def __init__(self, **kwargs):
            calls.update(kwargs)

    fake_module = types.ModuleType("langchain_openai")
    fake_module.ChatOpenAI = FakeChatOpenAI
    monkeypatch.setitem(sys.modules, "langchain_openai", fake_module)
    monkeypatch.setenv("MODEL_PROVIDER", "openai-compatible")
    monkeypatch.setenv("MODEL_BASE_URL", "https://inference.example/v1")
    monkeypatch.setenv("MODEL_NAME", "tool-model")
    monkeypatch.setenv("MODEL_API_KEY", "runtime-secret")
    monkeypatch.setenv("ENVIRONMENT", "production")

    model_provider.create_chat_model()

    assert calls["model"] == "tool-model"
    assert calls["base_url"] == "https://inference.example/v1"
    assert calls["api_key"] == "runtime-secret"
    assert calls["temperature"] == 0
    assert calls["max_retries"] == 1
