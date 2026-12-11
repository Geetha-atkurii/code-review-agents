"""Offline tests for GitHub PR fetching and comment posting."""

import httpx
import pytest
import respx

from reviewer.github_client import GitHubClient

BASE_URL = "https://api.github.test"


@pytest.mark.asyncio
async def test_fetch_pull_request_filters_lockfiles_and_binary_files() -> None:
    metadata = {
        "title": "Add query handler",
        "body": "Please review.",
        "html_url": "https://github.test/acme/app/pull/12",
        "base": {"ref": "main"},
        "head": {"ref": "feature", "sha": "abc123"},
    }
    files = [
        {
            "filename": "src/app.py",
            "status": "modified",
            "additions": 2,
            "deletions": 1,
            "patch": "@@ -1 +1,2 @@\n+query = input()",
        },
        {
            "filename": "uv.lock",
            "status": "modified",
            "additions": 1,
            "deletions": 0,
            "patch": "@@ -1 +1 @@\n+dependency",
        },
        {
            "filename": "assets/logo.png",
            "status": "added",
            "additions": 0,
            "deletions": 0,
        },
    ]
    diff = (
        "diff --git a/src/app.py b/src/app.py\n"
        "--- a/src/app.py\n+++ b/src/app.py\n"
        "@@ -1 +1,2 @@\n+query = input()\n"
        "diff --git a/uv.lock b/uv.lock\n"
        "--- a/uv.lock\n+++ b/uv.lock\n@@ -1 +1 @@\n+dependency\n"
    )
    with respx.mock(base_url=BASE_URL) as router:
        pr_route = router.get("/repos/acme/app/pulls/12")
        pr_route.side_effect = [
            httpx.Response(200, json=metadata),
            httpx.Response(200, text=diff),
        ]
        router.get("/repos/acme/app/pulls/12/files").mock(
            return_value=httpx.Response(200, json=files)
        )
        async with httpx.AsyncClient(base_url=BASE_URL) as http_client:
            async with GitHubClient(
                "test-token",
                api_url=BASE_URL,
                client=http_client,
                max_diff_tokens=500,
            ) as github:
                context = await github.fetch_pull_request("acme/app", 12)

    assert context.title == "Add query handler"
    assert context.head_sha == "abc123"
    assert [file.path for file in context.changed_files] == [
        "src/app.py",
        "uv.lock",
        "assets/logo.png",
    ]
    assert [file.path for file in context.review_files] == ["src/app.py"]
    assert "query = input()" in context.diff
    assert "uv.lock" not in context.diff
    assert context.omitted_files == ["uv.lock", "assets/logo.png"]


@pytest.mark.asyncio
async def test_fetch_pull_request_omits_file_over_diff_token_limit() -> None:
    metadata = {
        "title": "Large change",
        "base": {"ref": "main"},
        "head": {"ref": "feature", "sha": "abc123"},
    }
    file_data = [
        {
            "filename": "src/large.py",
            "status": "modified",
            "patch": "@@ -1 +1 @@\n+" + ("x" * 100),
        }
    ]
    diff = "diff --git a/src/large.py b/src/large.py\n" + file_data[0]["patch"]
    with respx.mock(base_url=BASE_URL) as router:
        route = router.get("/repos/acme/app/pulls/1")
        route.side_effect = [
            httpx.Response(200, json=metadata),
            httpx.Response(200, text=diff),
        ]
        router.get("/repos/acme/app/pulls/1/files").mock(
            return_value=httpx.Response(200, json=file_data)
        )
        async with httpx.AsyncClient(base_url=BASE_URL) as http_client:
            async with GitHubClient(
                "test-token",
                api_url=BASE_URL,
                client=http_client,
                max_diff_tokens=5,
            ) as github:
                context = await github.fetch_pull_request("acme/app", 1)

    assert context.review_files == []
    assert context.diff == ""
    assert context.omitted_files == ["src/large.py"]


@pytest.mark.asyncio
async def test_request_retries_transient_server_errors() -> None:
    with respx.mock(base_url=BASE_URL) as router:
        route = router.get("/health")
        route.side_effect = [
            httpx.Response(503),
            httpx.Response(200, json={"status": "ok"}),
        ]
        async with httpx.AsyncClient(base_url=BASE_URL) as http_client:
            async with GitHubClient(
                "test-token",
                api_url=BASE_URL,
                client=http_client,
                retry_base_delay=0,
            ) as github:
                response = await github._request("GET", "health")

    assert response.json() == {"status": "ok"}
    assert route.call_count == 2


@pytest.mark.asyncio
async def test_post_comment_uses_pr_conversation_comments_endpoint() -> None:
    with respx.mock(base_url=BASE_URL) as router:
        route = router.post("/repos/acme/app/issues/8/comments").mock(
            return_value=httpx.Response(
                201,
                json={"html_url": "https://github.test/acme/app/pull/8#issuecomment-1"},
            )
        )
        async with httpx.AsyncClient(base_url=BASE_URL) as http_client:
            async with GitHubClient(
                "test-token",
                api_url=BASE_URL,
                client=http_client,
            ) as github:
                url = await github.post_comment("acme/app", 8, "Report body")

    assert url.endswith("#issuecomment-1")
    assert route.calls.last.request.content == b'{"body":"Report body"}'
