"""Quality and test coverage review agent."""

from pathlib import Path

from reviewer.agents.base import BaseAgent


class QualityAgent(BaseAgent):
    """Find quality issues and changed logic lacking tests."""

    def __init__(self, **kwargs: object) -> None:
        super().__init__(
            name="Quality",
            prompt_version="quality_v1",
            prompt_path=Path(__file__).resolve().parents[3] / "prompts" / "quality_v1.md",
            **kwargs,  # type: ignore[arg-type]
        )
