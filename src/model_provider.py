"""Provider selection for Ollama and OpenAI-compatible inference endpoints."""
from __future__ import annotations

import os
from urllib.parse import urlparse


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} must be configured")
    return value


def create_chat_model():
    """Create the configured chat model; secrets are read only at runtime."""
    provider = os.getenv("MODEL_PROVIDER", "ollama").strip().lower()
    if provider == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(
            model=os.getenv("OLLAMA_MODEL", "llama3.1:8b"),
            base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
            temperature=0,
        )
    if provider == "openai-compatible":
        base_url = _required("MODEL_BASE_URL")
        parsed = urlparse(base_url)
        development = os.getenv("ENVIRONMENT", "production").lower() == "development"
        if parsed.scheme != "https" and not (
            development and parsed.scheme == "http"
            and parsed.hostname in {"localhost", "127.0.0.1"}
        ):
            raise RuntimeError("MODEL_BASE_URL must use HTTPS outside local development")
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=_required("MODEL_NAME"),
            base_url=base_url,
            api_key=_required("MODEL_API_KEY"),
            temperature=0,
            timeout=float(os.getenv("MODEL_TIMEOUT_SECONDS", "60")),
            max_retries=1,
        )
    raise RuntimeError("MODEL_PROVIDER must be 'ollama' or 'openai-compatible'")


def probe_chat_model() -> None:
    """Perform a low-cost provider connectivity check without user content."""
    provider = os.getenv("MODEL_PROVIDER", "ollama").strip().lower()
    if provider == "ollama":
        from urllib.request import urlopen
        base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        with urlopen(base + "/api/tags", timeout=5):
            return
    if provider == "openai-compatible":
        from urllib.request import Request, urlopen
        base = _required("MODEL_BASE_URL").rstrip("/")
        request = Request(
            base + "/models",
            headers={"Authorization": f"Bearer {_required('MODEL_API_KEY')}"},
            method="GET",
        )
        with urlopen(request, timeout=5):
            return
    raise RuntimeError("Unsupported MODEL_PROVIDER")
