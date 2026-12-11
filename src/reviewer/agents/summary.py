"""Pull request summary agent."""

from pathlib import Path

from reviewer.agents.base import BaseAgent


class SummaryAgent(BaseAgent):
    """Write a concise change description and reviewer focus."""

    def __init__(self, **kwargs: object) -> None:
        super().__init__(
            name="Summary",
            prompt_version="summary_v1",
            prompt_path=Path(__file__).resolve().parents[3] / "prompts" / "summary_v1.md",
            **kwargs,  # type: ignore[arg-type]
        )
