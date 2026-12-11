"""Tests for the shared tool-calling agent loop."""

from pathlib import Path
from typing import Any

import pytest

from reviewer.agents.base import BaseAgent
from reviewer.llm import LLMClient, LLMResponse, ToolCall
from reviewer.schemas import TokenUsage
from reviewer.tools.read_only import ReadOnlyTools


class CannedLLM(LLMClient):
    """Return a tool call once and then a structured final response."""

    def __init__(self) -> None:
        self.responses = [
            LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="tool-1",
                        name="get_file",
                        arguments={"path": "src/app.py", "ref": "HEAD"},
                    )
                ],
                token_usage=TokenUsage(input_tokens=20, output_tokens=10),
            ),
            LLMResponse(
                text=(
                    '{"findings":[{"file":"src/app.py","line":3,'
                    '"severity":"high","category":"security",'
                    '"message":"SQL concatenation.","confidence":0.95},'
                    '{"file":"","line":0,"severity":"high","category":"security",'
                    '"message":"Invalid finding.","confidence":0.9}],'
                    '"summary":"Checks SQL handling."}'
                ),
                token_usage=TokenUsage(input_tokens=30, output_tokens=15),
            ),
        ]
        self.calls = 0

    async def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int = 2_000,
    ) -> LLMResponse:
        response = self.responses[min(self.calls, len(self.responses) - 1)]
        self.calls += 1
        return response


@pytest.mark.asyncio
async def test_agent_executes_read_only_tool_and_drops_invalid_findings(
    tmp_path: Path,
) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("cursor.execute('SELECT ' + name)\n")
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Review the diff.", encoding="utf-8")
    llm = CannedLLM()
    tools = ReadOnlyTools(
        github=None,
        repository="local",
        ref="HEAD",
        local_root=tmp_path,
    )
    agent = BaseAgent(
        name="Security",
        prompt_version="security_v1",
        prompt_path=prompt,
        llm=llm,
        model="test-model",
        tools=tools,
        max_iterations=5,
    )

    result = await agent.run("diff --git a/src/app.py b/src/app.py")

    assert llm.calls == 2
    assert result.tool_call_count == 1
    assert len(result.findings) == 1
    assert result.findings[0].file == "src/app.py"
    assert result.token_usage.input_tokens == 50
