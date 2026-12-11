"""Security review agent."""

from pathlib import Path

from reviewer.agents.base import BaseAgent


class SecurityAgent(BaseAgent):
    """Find security vulnerabilities in pull request changes."""

    def __init__(self, **kwargs: object) -> None:
        super().__init__(
            name="Security",
            prompt_version="security_v1",
            prompt_path=Path(__file__).resolve().parents[3] / "prompts" / "security_v1.md",
            **kwargs,  # type: ignore[arg-type]
        )
