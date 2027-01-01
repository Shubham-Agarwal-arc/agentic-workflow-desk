"""Provider selection with bounded model output and request timeouts."""
from __future__ import annotations

import os
from urllib.parse import urlparse


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} must be configured")
    return value


def _model_limits() -> tuple[int, float]:
    try:
        max_output = int(os.getenv("MODEL_MAX_OUTPUT_TOKENS", "800"))
        timeout = float(os.getenv("MODEL_TIMEOUT_SECONDS", "60"))
    except ValueError as error:
        raise RuntimeError("Model token and timeout limits must be numeric") from error
    if not 1 <= max_output <= 2000:
        raise RuntimeError("MODEL_MAX_OUTPUT_TOKENS must be between 1 and 2000")
    if not 1 <= timeout <= 120:
        raise RuntimeError("MODEL_TIMEOUT_SECONDS must be between 1 and 120")
    return max_output, timeout


def create_chat_model():
    """Create the configured chat model; secrets are read only at runtime."""
    max_output, timeout = _model_limits()
    provider = os.getenv("MODEL_PROVIDER", "ollama").strip().lower()
    if provider == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(
            model=os.getenv("OLLAMA_MODEL", "llama3.1:8b"),
            base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
            temperature=0,
            num_predict=max_output,
            client_kwargs={"timeout": timeout},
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
            max_tokens=max_output,
            timeout=timeout,
            max_retries=1,
        )
    raise RuntimeError("MODEL_PROVIDER must be 'ollama' or 'openai-compatible'")


def probe_chat_model() -> None:
    """Validate model configuration without calling a provider listing API."""
    create_chat_model()
