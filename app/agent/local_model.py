"""
app/agent/local_model.py
────────────────────────
Local LLM integration using LangChain Ollama (e.g., Qwen 3.5 4B).
Kept separate from cloud model providers so you can switch between cloud
(Google Gemini / OpenAI) and local Ollama via MODEL_PROVIDER in .env
without replacing the cloud setup.

Setup when ready to run locally:
  1. Install the LangChain Ollama package:
       pip install langchain-ollama
  2. Pull the Qwen 3.5 4B model in Ollama:
       ollama pull qwen3.5:4b
  3. Set in .env:
       MODEL_PROVIDER=ollama
       OLLAMA_MODEL=qwen3.5:4b
       OLLAMA_BASE_URL=http://localhost:11434
"""

from __future__ import annotations

from langchain_core.language_models.chat_models import BaseChatModel

from app.core.config import get_settings

DEFAULT_LOCAL_OLLAMA_MODEL = "qwen3.5:4b"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OLLAMA_NUM_CTX = 16384


def get_local_ollama_model(
    model_name: str | None = None,
    base_url: str | None = None,
    temperature: float = 0.0,
    num_ctx: int | None = None,
) -> BaseChatModel:
    """
    Create a ChatOllama instance configured for local tool-calling inference.

    Defaults to Settings.ollama_model (qwen3.5:4b), Settings.ollama_base_url
    (http://localhost:11434), and Settings.ollama_num_ctx (16384) so all
    registered hotel tool schemas fit without Ollama's default 4096-token truncation.
    """
    try:
        from langchain_ollama import ChatOllama
    except ImportError as exc:
        raise ImportError(
            "langchain-ollama is required to use MODEL_PROVIDER='ollama'. "
            "Install it with: pip install langchain-ollama"
        ) from exc

    settings = get_settings()
    chosen_model = model_name or settings.ollama_model or DEFAULT_LOCAL_OLLAMA_MODEL
    chosen_base_url = base_url or settings.ollama_base_url or DEFAULT_OLLAMA_BASE_URL
    chosen_num_ctx = num_ctx or settings.ollama_num_ctx or DEFAULT_OLLAMA_NUM_CTX

    return ChatOllama(
        model=chosen_model,
        base_url=chosen_base_url,
        temperature=temperature,
        num_ctx=chosen_num_ctx,
        reasoning=False,
    )
