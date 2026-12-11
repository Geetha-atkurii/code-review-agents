# code-review-agents

An asynchronous Python tool that reviews GitHub pull requests with cooperating security, quality, and summary agents. It uses Pydantic v2 output schemas, Anthropic native tool calling, bounded read-only tools, and a coordinator that posts one Markdown conversation comment.

## Architecture

```text
pull_request event
  -> GitHub REST context (metadata, changed files, diff)
  -> asyncio.gather
       -> Security agent -> read-only tools
       -> Quality agent  -> read-only tools
       -> Summary agent  -> read-only tools
  -> validate and merge findings
  -> deduplicate/rank
  -> JSONL traces
  -> one PR issue comment (or local dry-run output)
```

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)
- An Anthropic API key
- A GitHub personal access token for local PR reviews

Set an API spending limit in Anthropic before using the tool.

## Setup

```bash
cd code-review-agents
cp .env.example .env
uv sync --group dev
```

Put `ANTHROPIC_API_KEY` and `GITHUB_TOKEN` in `.env` or your process environment.

### Local diff dry-run

```bash
uv run reviewer dry-run --diff path/to/change.diff
```

The diff and all PR text are wrapped in delimited blocks and explicitly treated as untrusted data.

### Fetch and review a PR

```bash
uv run reviewer review --repo owner/name --pr 123
```

Dry-run output only:

```bash
uv run reviewer review --repo owner/name --pr 123 --dry-run
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `anthropic` | Provider; Anthropic is currently implemented |
| `ANTHROPIC_API_KEY` | none | Anthropic authentication |
| `MODEL_NAME` | `claude-3-5-sonnet-latest` | Model name |
| `GITHUB_TOKEN` | none | GitHub REST authentication |
| `MAX_DIFF_TOKENS` | `20000` | Estimated diff-token budget |
| `MAX_TOOL_ITERATIONS` | `5` | Maximum model/tool iterations |
| `ENABLE_LINTER` | `false` | Permit local Ruff tool calls |
| `LOG_PATH` | `reviewer.jsonl` | JSONL trace destination |

Only diff files within the estimated budget are sent. Lockfiles, binary files, common generated directories, and generated/minified files are omitted.

## GitHub Action

Add `ANTHROPIC_API_KEY` as a repository Actions secret. The workflow on `.github/workflows/review.yml` triggers for `pull_request` events opened or synchronized. The built-in `GITHUB_TOKEN` is enough to fetch PR context and post a standard conversation comment.

Pull requests originating from forks do not receive repository secrets in the `pull_request` event, including `ANTHROPIC_API_KEY`. Forked PR reviews therefore need a secret-safe alternative or a manual/dry-run workflow. The repository intentionally does not use `pull_request_target`, because that context exposes repository secrets and write permissions to untrusted PR code.

## Safety

- Agents receive no write tools.
- The coordinator alone has a GitHub comment endpoint and cannot approve or merge PRs.
- Prompt text warns agents that diff content is untrusted.
- Every agent tool loop is capped at five iterations.
- Diff size is estimated and capped.
- A failed agent is reported as skipped; remaining agents still produce a report.
- Logs redact AWS keys, GitHub tokens, OpenAI-style keys, private keys, and common API-key/password/token assignments.

Assumption: token size is estimated as 1 token per 4 UTF-8 characters. Provider-specific usage should be used in production cost reports.

## Tests and evaluation

```bash
uv run pytest
uv run ruff check
uv run mypy src
uv run python scripts/evaluate.py
```

The fixture under `tests/fixtures/` contains a hardcoded key, SQL concatenation, an unused import, and a changed function without test changes.

Expected placeholder evaluation results:

| Metric | Result |
|---|---:|
| Recall | TBD |
| False positives per review | TBD |
| Average latency | TBD |
| Estimated cost per review | TBD |

Run `scripts/evaluate.py` against real API-backed results to replace these placeholders. The offline fixture script returns deterministic local metrics and is not a substitute for provider evaluation.

Resume sample:

> Multi-Agent Code Review Assistant (Python, LLM Tool Calling, GitHub Actions, Pydantic, Docker) — Built a multi-agent GitHub PR review system with structured security, quality, and summary outputs, and JSONL audit traces.

## Docker

```bash
docker build -t code-review-agents .
docker run --rm \
  -e ANTHROPIC_API_KEY \
  -e GITHUB_TOKEN \
  code-review-agents review --repo owner/name --pr 123 --dry-run
```
>>>>>>> 7e8f7ae (Add multi-agent code review assistant)
