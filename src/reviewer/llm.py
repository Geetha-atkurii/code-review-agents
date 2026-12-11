"""Provider-neutral LLM interface and Anthropic implementation."""

from abc import ABC, abstractmethod
from typing import Any, cast

import anthropic
from pydantic import BaseModel, ConfigDict, Field

from reviewer.schemas import TokenUsage


class ToolCall(BaseModel):
    """A provider-normalized tool call."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    id: str
    name: str
    arguments: dict[str, Any]


class LLMResponse(BaseModel):
    """A provider-normalized completion response."""

    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    token_usage: TokenUsage


class LLMClient(ABC):
    """Small interface for native-tool-calling LLM providers."""

    @abstractmethod
    async def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int = 2_000,
    ) -> LLMResponse:
        """Request one model turn."""


class AnthropicClient(LLMClient):
    """Anthropic implementation using the SDK's native tools."""

    def __init__(self, api_key: str, model: str) -> None:
        self.model = model
        self._client = anthropic.AsyncAnthropic(api_key=api_key)

    async def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int = 2_000,
    ) -> LLMResponse:
        response = await self._client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=cast(Any, messages),
            tools=cast(Any, tools),
        )
        text_parts: list[str] = []
        calls: list[ToolCall] = []
        for block in response.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                arguments = block.input if isinstance(block.input, dict) else {}
                calls.append(ToolCall(id=block.id, name=block.name, arguments=arguments))
        usage = response.usage
        return LLMResponse(
            text="\n".join(text_parts),
            tool_calls=calls,
            token_usage=TokenUsage(
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
            ),
        )
