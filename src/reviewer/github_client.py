"""Asynchronous GitHub REST API client for pull request context and comments."""

import asyncio
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import quote, urlparse

import httpx
from pydantic import BaseModel, ConfigDict, Field

_LOCKFILE_NAMES = {
    "cargo.lock",
    "composer.lock",
    "gemfile.lock",
    "go.sum",
    "package-lock.json",
    "poetry.lock",
    "pnpm-lock.yaml",
    "yarn.lock",
    "uv.lock",
}
_BINARY_SUFFIXES = {
    ".7z",
    ".avif",
    ".gif",
    ".ico",
    ".jpeg",
    ".jpg",
    ".mp3",
    ".mp4",
    ".pdf",
    ".png",
    ".pyc",
    ".so",
    ".webp",
    ".zip",
}
_GENERATED_DIRS = {"build", "dist", "generated", "vendor"}
_TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}


class ChangedFile(BaseModel):
    """A file reported by GitHub as changed in a pull request."""

    model_config = ConfigDict(populate_by_name=True)

    path: str = Field(validation_alias="filename")
    status: str
    additions: int = Field(default=0, ge=0)
    deletions: int = Field(default=0, ge=0)
    patch: str | None = None
    previous_filename: str | None = None


class PullRequestContext(BaseModel):
    """Reviewable pull request data fetched from GitHub."""

    repository: str
    number: int
    title: str
    body: str
    html_url: str
    base_ref: str
    head_ref: str
    head_sha: str
    changed_files: list[ChangedFile]
    review_files: list[ChangedFile]
    diff: str
    omitted_files: list[str] = Field(default_factory=list)


class GitHubAPIError(RuntimeError):
    """Raised when a GitHub API request fails after retrying if appropriate."""


def should_skip_file(path: str) -> bool:
    """Return whether a path is a lockfile, generated artifact, or binary."""
    normalized = path.replace("\\", "/").lower()
    parts = PurePosixPath(normalized).parts
    filename = parts[-1] if parts else normalized
    suffix = PurePosixPath(filename).suffix

    return (
        filename in _LOCKFILE_NAMES
        or filename.endswith(".lock")
        or suffix in _BINARY_SUFFIXES
        or filename.endswith((".min.js", ".min.css"))
        or any(part in _GENERATED_DIRS for part in parts)
        or any(marker in filename for marker in (".generated.", ".g.", "_pb2."))
    )


def estimate_tokens(text: str) -> int:
    """Estimate token count conservatively without requiring a provider tokenizer."""
    return (len(text) + 3) // 4


def _diff_sections(diff: str) -> list[str]:
    sections: list[str] = []
    current: list[str] = []
    for line in diff.splitlines(keepends=True):
        if line.startswith("diff --git "):
            if current:
                sections.append("".join(current))
            current = [line]
        elif current:
            current.append(line)
    if current:
        sections.append("".join(current))
    return sections


def _section_matches(section: str, file: ChangedFile) -> bool:
    header = section.splitlines()[0] if section else ""
    paths = (file.path, file.previous_filename or file.path)
    return any(f"a/{path}" in header or f"b/{path}" in header for path in paths)


def _build_file_section(file: ChangedFile) -> str:
    old_path = file.previous_filename or file.path
    return (
        f"diff --git a/{old_path} b/{file.path}\n"
        f"--- a/{old_path}\n"
        f"+++ b/{file.path}\n"
        f"{file.patch or ''}"
    )


def _select_review_diff(
    raw_diff: str,
    files: list[ChangedFile],
    max_tokens: int,
) -> tuple[list[ChangedFile], str, list[str]]:
    eligible = [
        file for file in files if not should_skip_file(file.path) and file.patch is not None
    ]
    sections = _diff_sections(raw_diff)
    selected_sections: dict[str, str] = {}
    for file in eligible:
        section = next((part for part in sections if _section_matches(part, file)), None)
        selected_sections[file.path] = section or _build_file_section(file)

    included: list[ChangedFile] = []
    omitted: list[str] = []
    output: list[str] = []
    token_count = 0
    for file in eligible:
        section = selected_sections[file.path]
        section_tokens = estimate_tokens(section)
        if section_tokens > max_tokens or token_count + section_tokens > max_tokens:
            omitted.append(file.path)
            continue
        included.append(file)
        output.append(section)
        token_count += section_tokens

    eligible_paths = {file.path for file in eligible}
    omitted.extend(file.path for file in files if file.path not in eligible_paths)
    return included, "".join(output), omitted


class GitHubClient:
    """Fetch pull request context and post a single issue comment."""

    def __init__(
        self,
        token: str,
        *,
        api_url: str = "https://api.github.com",
        client: httpx.AsyncClient | None = None,
        max_attempts: int = 3,
        max_diff_tokens: int = 20_000,
        retry_base_delay: float = 0.25,
    ) -> None:
        if not token:
            raise ValueError("A GitHub token is required.")
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1.")
        self._api_url = api_url.rstrip("/")
        self._max_attempts = max_attempts
        self._max_diff_tokens = max_diff_tokens
        self._retry_base_delay = retry_base_delay
        self._client = client or httpx.AsyncClient(
            base_url=self._api_url,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "User-Agent": "code-review-agents",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            timeout=httpx.Timeout(30.0),
        )
        self._owns_client = client is None

    async def __aenter__(self) -> "GitHubClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close the underlying HTTP client when this instance owns it."""
        if self._owns_client:
            await self._client.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        json: dict[str, object] | None = None,
        params: dict[str, str | int | float | bool | None] | None = None,
    ) -> httpx.Response:
        url = f"{self._api_url}/{path.lstrip('/')}"
        if urlparse(url).netloc != urlparse(self._api_url).netloc:
            raise ValueError("GitHub API requests must remain on the configured host.")

        for attempt in range(self._max_attempts):
            try:
                response = await self._client.request(
                    method,
                    url,
                    headers=headers,
                    json=json,
                    params=params,
                )
            except httpx.TransportError as exc:
                if attempt + 1 == self._max_attempts:
                    raise GitHubAPIError(
                        f"GitHub request failed after {self._max_attempts} attempts."
                    ) from exc
                await asyncio.sleep(self._retry_base_delay * (2**attempt))
                continue

            if response.status_code in _TRANSIENT_STATUS_CODES:
                if attempt + 1 < self._max_attempts:
                    await asyncio.sleep(self._retry_base_delay * (2**attempt))
                    continue
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                raise GitHubAPIError(f"GitHub API returned HTTP {response.status_code}.") from exc
            return response

        raise GitHubAPIError("GitHub request failed without a response.")

    async def fetch_pull_request(
        self,
        repository: str,
        number: int,
    ) -> PullRequestContext:
        """Fetch PR metadata, file list, and unified diff, applying review limits."""
        if not repository or "/" not in repository:
            raise ValueError("repository must be in owner/name form.")
        if number < 1:
            raise ValueError("pull request number must be positive.")
        endpoint = f"repos/{repository}/pulls/{number}"
        metadata_response = await self._request("GET", endpoint)
        metadata = metadata_response.json()
        if not isinstance(metadata, dict):
            raise GitHubAPIError("GitHub returned invalid pull request metadata.")

        files = await self._fetch_changed_files(endpoint)
        diff_response = await self._request(
            "GET",
            endpoint,
            headers={"Accept": "application/vnd.github.v3.diff"},
        )
        raw_diff = diff_response.text
        review_files, filtered_diff, omitted_files = _select_review_diff(
            raw_diff,
            files,
            self._max_diff_tokens,
        )

        base = metadata.get("base")
        head = metadata.get("head")
        if not isinstance(base, dict) or not isinstance(head, dict):
            raise GitHubAPIError("GitHub returned incomplete pull request references.")
        head_sha = head.get("sha")
        base_ref = base.get("ref")
        head_ref = head.get("ref")
        if not all(isinstance(value, str) for value in (head_sha, base_ref, head_ref)):
            raise GitHubAPIError("GitHub returned invalid branch metadata.")

        return PullRequestContext(
            repository=repository,
            number=number,
            title=str(metadata.get("title", "")),
            body=str(metadata.get("body") or ""),
            html_url=str(metadata.get("html_url", "")),
            base_ref=base_ref,
            head_ref=head_ref,
            head_sha=head_sha,
            changed_files=files,
            review_files=review_files,
            diff=filtered_diff,
            omitted_files=omitted_files,
        )

    async def _fetch_changed_files(self, endpoint: str) -> list[ChangedFile]:
        files: list[ChangedFile] = []
        page = 1
        while True:
            response = await self._request(
                "GET",
                f"{endpoint}/files",
                params={"per_page": 100, "page": page},
            )
            payload: Any = response.json()
            if not isinstance(payload, list):
                raise GitHubAPIError("GitHub returned an invalid changed-files response.")
            page_files = [ChangedFile.model_validate(item) for item in payload]
            files.extend(page_files)
            if len(page_files) < 100:
                return files
            page += 1

    async def post_comment(self, repository: str, number: int, body: str) -> str:
        """Post the coordinator's single report as a PR conversation comment."""
        response = await self._request(
            "POST",
            f"repos/{repository}/issues/{number}/comments",
            json={"body": body},
        )
        payload: Any = response.json()
        comment_url = payload.get("html_url") if isinstance(payload, dict) else None
        if not isinstance(comment_url, str):
            raise GitHubAPIError("GitHub created a comment without returning its URL.")
        return comment_url

    async def get_file(self, repository: str, path: str, ref: str) -> str:
        """Read a UTF-8 file from a repository ref."""
        encoded_path = "/".join(quote(part, safe="") for part in path.split("/"))
        response = await self._request(
            "GET",
            f"repos/{repository}/contents/{encoded_path}",
            params={"ref": ref},
            headers={"Accept": "application/vnd.github.raw+json"},
        )
        return response.text

    async def search_code(self, repository: str, query: str) -> str:
        """Search code in the repository and return matched file paths."""
        response = await self._request(
            "GET",
            "search/code",
            params={"q": f"{query} repo:{repository}", "per_page": 20},
        )
        payload: Any = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise GitHubAPIError("GitHub returned an invalid code-search response.")
        paths: list[str] = []
        for item in payload["items"]:
            if isinstance(item, dict) and isinstance(item.get("path"), str):
                paths.append(item["path"])
        return "\n".join(paths)
