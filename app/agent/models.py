"""
app/agent/models.py
───────────────────
Configurable chat model provider supporting Google Gemini, OpenAI,
and a deterministic fake model for high-speed offline testing.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable
from pydantic import Field

from app.core.config import get_settings


class DeterministicFakeChatModel(BaseChatModel):
    """
    Deterministic chat model for unit/integration tests that yields scripted responses
    or tool calls in sequential order without making external API requests.
    """

    messages: list[Any] = Field(default_factory=list)
    index: int = 0

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        if self.index < len(self.messages):
            msg = self.messages[self.index]
            self.index += 1
        else:
            msg = "I am at your service. How may I assist you today?"

        if isinstance(msg, str):
            ai_msg = AIMessage(content=msg)
        else:
            ai_msg = msg
        return ChatResult(generations=[ChatGeneration(message=ai_msg)])

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> Runnable[Any, Any]:
        return self.bind(tools=tools, **kwargs)

    @property
    def _llm_type(self) -> str:
        return "deterministic-fake"


def get_chat_model(
    provider: str | None = None,
    model_name: str | None = None,
    api_key: str | None = None,
    temperature: float = 0.0,
) -> BaseChatModel:
    """
    Factory creating a configured LangChain chat model.
    Defaults to configuration from Settings (e.g. google_gemini with gemini-2.0-flash).
    """
    settings = get_settings()
    chosen_provider = provider or settings.model_provider

    if chosen_provider == "google_gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        key = api_key or settings.google_api_key
        model = model_name or settings.gemini_model
        return ChatGoogleGenerativeAI(
            model=model,
            google_api_key=key,
            temperature=temperature,
        )

    if chosen_provider == "openai":
        from langchain_openai import ChatOpenAI

        key = api_key or settings.openai_api_key
        model = model_name or settings.openai_model
        return ChatOpenAI(
            model=model,
            api_key=key,
            temperature=temperature,
        )

    if chosen_provider == "ollama":
        from app.agent.local_model import get_local_ollama_model

        return get_local_ollama_model(
            model_name=model_name,
            temperature=temperature,
        )

    if chosen_provider in ("fake", "test"):
        return DeterministicFakeChatModel()

    raise ValueError(f"Unsupported model provider: {chosen_provider}")
