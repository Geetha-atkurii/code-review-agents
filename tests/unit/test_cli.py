"""Tests for local CLI diff handling."""

from pathlib import Path

import pytest

import reviewer.cli as cli
from reviewer.cli import main


def test_dry_run_prints_local_diff(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    diff_file = tmp_path / "change.diff"
    diff_file.write_text("diff --git a/a.py b/a.py\n", encoding="utf-8")

    async def fake_review(*args: object, **kwargs: object) -> str:
        return "## Automated PR Review"

    monkeypatch.setattr(cli, "_review_diff", fake_review)
    monkeypatch.setattr("sys.argv", ["reviewer", "dry-run", "--diff", str(diff_file)])

    main()

    output = capsys.readouterr().out
    assert "## Automated PR Review" in output
