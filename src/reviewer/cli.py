"""Command-line entry point for local diff inspection and PR reviews."""

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

from reviewer.agents.quality import QualityAgent
from reviewer.agents.security import SecurityAgent
from reviewer.agents.summary import SummaryAgent
from reviewer.config import get_settings
from reviewer.coordinator import Coordinator, format_review_comment
from reviewer.github_client import GitHubClient
from reviewer.llm import LLMClient
from reviewer.logging_utils import JsonlLogger
from reviewer.providers import create_llm
from reviewer.tools.read_only import ReadOnlyTools


def _print_diff(diff: str, *, label: str) -> None:
    print(f"Dry-run input: {label}")
    print(diff, end="" if diff.endswith("\n") or not diff else "\n")


def _make_coordinator(
    llm: LLMClient,
    tools: ReadOnlyTools,
    *,
    log_path: Path,
    run_id: str,
    max_iterations: int,
) -> Coordinator:
    logger = JsonlLogger(log_path)

    def trace(event: dict[str, object]) -> None:
        logger.write(event)

    agent_args: dict[str, object] = {
        "llm": llm,
        "model": llm.model if hasattr(llm, "model") else "configured-model",
        "tools": tools,
        "max_iterations": max_iterations,
        "trace_logger": trace,
        "run_id": run_id,
    }
    agents = [
        SecurityAgent(**agent_args),
        QualityAgent(**agent_args),
        SummaryAgent(**agent_args),
    ]
    return Coordinator(agents, logger=logger, run_id=run_id)


async def _review_diff(
    diff: str,
    *,
    pr_reference: str,
    tools: ReadOnlyTools,
    post: bool,
    repository: str | None = None,
    number: int | None = None,
) -> str:
    settings = get_settings()
    llm = create_llm(settings)
    run_id = str(uuid.uuid4())
    coordinator = _make_coordinator(
        llm,
        tools,
        log_path=settings.log_path,
        run_id=run_id,
        max_iterations=settings.max_tool_iterations,
    )
    report = await coordinator.review(pr_reference, diff)
    comment = format_review_comment(report)
    if post:
        if settings.github_token is None:
            raise ValueError("GITHUB_TOKEN is required to post a review.")
        if repository is None or number is None:
            raise ValueError("repository and PR number are required for posting.")
        async with GitHubClient(
            settings.github_token.get_secret_value(),
            api_url=settings.github_api_url,
            max_diff_tokens=settings.max_diff_tokens,
        ) as github:
            await github.post_comment(repository, number, comment)
    return comment


async def _fetch_and_print_pr(repository: str, number: int) -> None:
    settings = get_settings()
    if settings.github_token is None:
        raise ValueError("GITHUB_TOKEN is required to fetch a pull request.")
    async with GitHubClient(
        settings.github_token.get_secret_value(),
        api_url=settings.github_api_url,
        max_diff_tokens=settings.max_diff_tokens,
    ) as github:
        context = await github.fetch_pull_request(repository, number)
    _print_diff(context.diff, label=f"{repository}#{number}")
    if context.omitted_files:
        print(f"\nOmitted files: {', '.join(context.omitted_files)}", file=sys.stderr)


async def _review_pr(repository: str, number: int, *, dry_run: bool) -> None:
    settings = get_settings()
    if settings.github_token is None:
        raise ValueError("GITHUB_TOKEN is required to fetch a pull request.")
    async with GitHubClient(
        settings.github_token.get_secret_value(),
        api_url=settings.github_api_url,
        max_diff_tokens=settings.max_diff_tokens,
    ) as github:
        context = await github.fetch_pull_request(repository, number)
        tools = ReadOnlyTools(
            github=github,
            repository=repository,
            ref=context.head_sha,
            enable_linter=settings.enable_linter,
        )
        comment = await _review_diff(
            context.diff,
            pr_reference=f"{repository}#{number}",
            tools=tools,
            post=not dry_run,
            repository=repository,
            number=number,
        )
    if context.omitted_files:
        print(f"Omitted files: {', '.join(context.omitted_files)}", file=sys.stderr)
    print(comment)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="reviewer")
    commands = parser.add_subparsers(dest="command", required=True)

    dry_run = commands.add_parser("dry-run", help="Inspect a local unified diff.")
    dry_run.add_argument("--diff", required=True, type=Path)

    review = commands.add_parser("review", help="Fetch a pull request for review.")
    review.add_argument("--repo", required=True, help="Repository in owner/name form.")
    review.add_argument("--pr", required=True, type=int, help="Pull request number.")
    review.add_argument(
        "--dry-run",
        action="store_true",
        help="Print fetched diff context without posting to GitHub.",
    )
    return parser


def main() -> None:
    """Run the command-line interface."""
    args = _build_parser().parse_args()
    if args.command == "dry-run":
        diff = args.diff.read_text(encoding="utf-8")
        settings = get_settings()
        tools = ReadOnlyTools(
            github=None,
            repository="local",
            ref="HEAD",
            local_root=Path.cwd(),
            enable_linter=settings.enable_linter,
        )
        comment = asyncio.run(
            _review_diff(
                diff,
                pr_reference=f"local:{args.diff}",
                tools=tools,
                post=False,
            )
        )
        print(comment)
        return
    if args.command == "review":
        asyncio.run(_review_pr(args.repo, args.pr, dry_run=args.dry_run))


if __name__ == "__main__":
    main()
