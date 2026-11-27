"""Azure OpenAI chat client with tool calling. Wrapped so tests can swap in a fake."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

log = logging.getLogger(__name__)


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class LLMResult:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    # The assistant message to append to the transcript before sending tool results back.
    raw_message: dict = field(default_factory=dict)


class LLMClient(Protocol):
    def complete(self, messages: list[dict], tools: list[dict] | None) -> LLMResult: ...


class UnconfiguredLLM:
    """Used when Azure OpenAI env vars are missing; the bot then sends its fallback reply."""

    def complete(self, messages: list[dict], tools: list[dict] | None) -> LLMResult:
        raise RuntimeError(
            "Azure OpenAI is not configured (AZURE_OPENAI_ENDPOINT / _API_KEY / _DEPLOYMENT)"
        )


def _parse_args(raw: str | None) -> dict:
    try:
        data = json.loads(raw or "{}")
    except json.JSONDecodeError:
        log.warning("Model produced invalid tool arguments: %r", raw)
        return {}
    return data if isinstance(data, dict) else {}


class AzureOpenAIClient:
    def __init__(self, settings, client: Any = None) -> None:
        if client is None:
            from openai import AzureOpenAI  # imported lazily so the app boots without the SDK in tests

            client = AzureOpenAI(
                azure_endpoint=settings.azure_openai_endpoint,
                api_key=settings.azure_openai_api_key,
                api_version=settings.azure_openai_api_version,
                timeout=25.0,
                max_retries=2,
            )
        self._client = client
        self._deployment = settings.azure_openai_deployment
        self._temperature = settings.llm_temperature
        self._max_tokens = settings.llm_max_tokens

    def _create(self, kwargs: dict[str, Any]):
        """Newer Azure deployments (o-series / GPT-5 class) reject `max_tokens` and a custom
        `temperature`. Adapt once per parameter instead of failing the customer's message."""
        for _ in range(3):
            try:
                return self._client.chat.completions.create(**kwargs)
            except Exception as exc:
                text = str(exc)
                if getattr(exc, "status_code", None) != 400:
                    raise
                if "max_completion_tokens" in text and "max_tokens" in kwargs:
                    kwargs["max_completion_tokens"] = kwargs.pop("max_tokens")
                elif "temperature" in text and "temperature" in kwargs:
                    kwargs.pop("temperature")
                else:
                    raise
        return self._client.chat.completions.create(**kwargs)

    def complete(self, messages: list[dict], tools: list[dict] | None) -> LLMResult:
        kwargs: dict[str, Any] = {
            "model": self._deployment,  # Azure: the deployment name
            "messages": messages,
            "temperature": self._temperature,
            "max_tokens": self._max_tokens,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        resp = self._create(kwargs)
        msg = resp.choices[0].message

        calls = [
            ToolCall(id=tc.id, name=tc.function.name, arguments=_parse_args(tc.function.arguments))
            for tc in (msg.tool_calls or [])
        ]
        raw: dict[str, Any] = {"role": "assistant", "content": msg.content}
        if msg.tool_calls:
            raw["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in msg.tool_calls
            ]
        return LLMResult(content=msg.content, tool_calls=calls, raw_message=raw)
