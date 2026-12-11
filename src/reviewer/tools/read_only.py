"""Read-only tools available to review agents."""

import asyncio
from pathlib import Path
from typing import Any

from reviewer.github_client import GitHubClient


class ReadOnlyTools:
    """Registry and implementations for tools that cannot mutate repository state."""

    def __init__(
        self,
        *,
        github: GitHubClient | None,
        repository: str,
        ref: str,
        local_root: Path | None = None,
        enable_linter: bool = False,
    ) -> None:
        self.github = github
        self.repository = repository
        self.ref = ref
        self.local_root = local_root
        self.enable_linter = enable_linter

    @property
    def definitions(self) -> list[dict[str, Any]]:
        """Anthropic-compatible tool definitions."""
        return [
            {
                "name": "get_file",
                "description": (
                    "Read a repository file. The path is relative to the repository root."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "ref": {"type": "string"},
                    },
                    "required": ["path"],
                },
            },
            {
                "name": "search_repo",
                "description": "Search repository code for related implementations.",
                "input_schema": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                },
            },
            {
                "name": "get_test_files",
                "description": "Find likely test files for a changed module path.",
                "input_schema": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                },
            },
            {
                "name": "run_linter",
                "description": "Run Ruff read-only analysis on a local Python file.",
                "input_schema": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                },
            },
        ]

    async def execute(self, name: str, arguments: dict[str, Any]) -> str:
        """Execute a named read-only tool or raise on unknown tools."""
        if name == "get_file":
            return await self.get_file(
                str(arguments.get("path", "")),
                str(arguments.get("ref") or self.ref),
            )
        if name == "search_repo":
            return await self.search_repo(str(arguments.get("query", "")))
        if name == "get_test_files":
            return await self.get_test_files(str(arguments.get("path", "")))
        if name == "run_linter":
            return await self.run_linter(str(arguments.get("path", "")))
        raise ValueError(f"Unknown tool: {name}")

    async def get_file(self, path: str, ref: str) -> str:
        """Read a file by GitHub ref or from a configured local checkout."""
        if not path:
            return ""
        if self.github is not None:
            return await self.github.get_file(self.repository, path, ref)
        if self.local_root is not None:
            candidate = (self.local_root / path).resolve()
            if candidate.is_relative_to(self.local_root.resolve()) and candidate.is_file():
                return candidate.read_text(encoding="utf-8")
        return ""

    async def search_repo(self, query: str) -> str:
        """Search GitHub code or use local filename matching."""
        if not query:
            return ""
        if self.github is not None:
            return await self.github.search_code(self.repository, query)
        if self.local_root is not None:
            matches: list[str] = []
            for candidate in self.local_root.rglob("*"):
                if candidate.is_file() and candidate.suffix not in {
                    ".pyc",
                    ".png",
                    ".jpg",
                }:
                    try:
                        if query.lower() in candidate.read_text(encoding="utf-8").lower():
                            matches.append(str(candidate.relative_to(self.local_root)))
                    except (UnicodeDecodeError, OSError):
                        continue
                if len(matches) >= 20:
                    break
            return "\n".join(matches)
        return ""

    async def get_test_files(self, path: str) -> str:
        """Return likely test files for a changed module."""
        module = Path(path)
        stem = module.stem
        candidates: set[str] = set()
        if self.local_root is not None:
            for candidate in self.local_root.rglob("*"):
                if not candidate.is_file():
                    continue
                name = candidate.name.lower()
                if "test" in name or "tests" in candidate.parts:
                    if stem.lower() in name or "test_" + stem.lower() in name:
                        candidates.add(str(candidate.relative_to(self.local_root)))
        candidates.update({f"tests/unit/test_{stem}.py", f"tests/test_{stem}.py"})
        return "\n".join(sorted(candidates))

    async def run_linter(self, path: str) -> str:
        """Run Ruff on a local file if enabled."""
        if not self.enable_linter or self.local_root is None or not path:
            return "Linter disabled."
        candidate = (self.local_root / path).resolve()
        if not candidate.is_relative_to(self.local_root.resolve()) or not candidate.is_file():
            return "File unavailable."
        proc = await asyncio.create_subprocess_exec(
            "ruff",
            "check",
            str(candidate),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        output = (stdout + stderr).decode("utf-8", errors="replace").strip()
        return output or "No Ruff findings."
