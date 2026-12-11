"""Parallel agent orchestration and review report formatting."""

import asyncio
import time
from typing import Any

from reviewer.agents.base import BaseAgent
from reviewer.logging_utils import JsonlLogger
from reviewer.schemas import (
    Finding,
    ReviewReport,
    Severity,
    SkippedAgent,
)

_SEVERITY_RANK = {
    Severity.CRITICAL: 4,
    Severity.HIGH: 3,
    Severity.MEDIUM: 2,
    Severity.LOW: 1,
}


def deduplicate_findings(findings: list[Finding]) -> list[Finding]:
    """Deduplicate by file, line, and category, retaining highest severity."""
    selected: dict[tuple[str, int, str], Finding] = {}
    for finding in findings:
        key = (finding.file, finding.line, finding.category.value)
        current = selected.get(key)
        if current is None or _SEVERITY_RANK[finding.severity] > _SEVERITY_RANK[current.severity]:
            selected[key] = finding
        elif (
            _SEVERITY_RANK[finding.severity] == _SEVERITY_RANK[current.severity]
            and finding.confidence > current.confidence
        ):
            selected[key] = finding
    return sorted(
        selected.values(),
        key=lambda finding: (
            -_SEVERITY_RANK[finding.severity],
            -finding.confidence,
            finding.file,
            finding.line,
        ),
    )


class Coordinator:
    """Run review agents concurrently and merge their outputs."""

    def __init__(
        self,
        agents: list[BaseAgent],
        *,
        logger: JsonlLogger | None = None,
        run_id: str = "local",
    ) -> None:
        self.agents = agents
        self.logger = logger
        self.run_id = run_id

    async def review(self, pr_reference: str, diff: str) -> ReviewReport:
        """Run all agents and return a partial report if one or more fail."""
        started = time.perf_counter()
        results = await asyncio.gather(
            *(agent.run(diff) for agent in self.agents),
            return_exceptions=True,
        )
        findings: list[Finding] = []
        summary = "No summary was produced."
        skipped: list[SkippedAgent] = []
        for agent, result in zip(self.agents, results, strict=True):
            if isinstance(result, BaseException):
                reason = str(result) or result.__class__.__name__
                skipped.append(SkippedAgent(agent=agent.name, reason=reason))
            else:
                findings.extend(result.findings)
                if agent.name == "Summary" and result.summary_text:
                    summary = result.summary_text
                self._log_agent_result(agent.name, result.model_dump(), result.latency_ms)

        report = ReviewReport(
            pr_reference=pr_reference,
            findings=deduplicate_findings(findings),
            summary=summary,
            skipped_agents=skipped,
        )
        if self.logger is not None:
            self.logger.write(
                {
                    "timestamp": time.time(),
                    "run_id": self.run_id,
                    "event": "coordinator_complete",
                    "latency_ms": max(1, int((time.perf_counter() - started) * 1000)),
                    "output": report.model_dump(),
                }
            )
        return report

    def _log_agent_result(
        self,
        agent: str,
        output: dict[str, Any],
        latency_ms: int,
    ) -> None:
        if self.logger is None:
            return
        self.logger.write(
            {
                "timestamp": time.time(),
                "run_id": self.run_id,
                "event": "agent_run",
                "agent": agent,
                "prompt_version": output.get("prompt_version"),
                "model": output.get("model"),
                "tool_calls": [],
                "tool_call_count": output.get("tool_call_count", 0),
                "token_usage": output.get("token_usage"),
                "latency_ms": latency_ms,
                "output": output,
            }
        )


def format_review_comment(report: ReviewReport) -> str:
    """Format one Markdown issue comment for GitHub."""
    lines = [
        "## Automated PR Review",
        "",
        "### Summary",
        "",
        report.summary,
        "",
        "### Findings",
        "",
    ]
    if report.findings:
        lines.extend(
            [
                "| Severity | File | Line | Category | Confidence | Message |",
                "|---|---|---:|---|---:|---|",
            ]
        )
        for finding in report.findings:
            message = finding.message.replace("|", "\\|").replace("\n", " ")
            lines.append(
                f"| {finding.severity.value} | `{finding.file}` | {finding.line} "
                f"| {finding.category.value} | {finding.confidence:.2f} | {message} |"
            )
    else:
        lines.append("_No line-anchored findings were raised._")

    if report.skipped_agents:
        lines.extend(["", "### Skipped checks", ""])
        for skipped in report.skipped_agents:
            reason = skipped.reason.replace("\n", " ")
            lines.append(f"- **{skipped.agent}:** {reason}")
    return "\n".join(lines)
