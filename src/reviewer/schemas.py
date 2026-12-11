"""Validated data models shared by agents and the review coordinator."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Severity(StrEnum):
    """Finding severity ordered by its impact."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Category(StrEnum):
    """Finding category used by the report."""

    SECURITY = "security"
    QUALITY = "quality"
    TESTS = "tests"
    SUMMARY = "summary"


class Finding(BaseModel):
    """A specific, line-anchored issue identified in a pull request."""

    model_config = ConfigDict(str_strip_whitespace=True)

    file: str = Field(min_length=1)
    line: int = Field(ge=1)
    severity: Severity
    category: Category
    message: str = Field(min_length=1)
    confidence: float = Field(ge=0, le=1)


class TokenUsage(BaseModel):
    """Token counts returned by an LLM provider."""

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)


class AgentResult(BaseModel):
    """Structured output and execution metadata for one agent."""

    agent: str = Field(min_length=1)
    prompt_version: str = Field(min_length=1)
    findings: list[Finding] = Field(default_factory=list)
    model: str = Field(min_length=1)
    token_usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: int = Field(ge=0)
    tool_call_count: int = Field(ge=0)
    summary_text: str | None = None


class SkippedAgent(BaseModel):
    """An agent that could not complete its review."""

    agent: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class ReviewReport(BaseModel):
    """Combined review output for a pull request."""

    pr_reference: str = Field(min_length=1)
    findings: list[Finding] = Field(default_factory=list)
    summary: str
    skipped_agents: list[SkippedAgent] = Field(default_factory=list)
