"""Tests for the planted-bug evaluation fixture."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from scripts.evaluate import evaluate


def test_fixture_expected_findings_and_offline_evaluation() -> None:
    fixture_dir = Path("tests/fixtures")
    diff = fixture_dir / "planted_bugs.diff"
    expected = fixture_dir / "expected_findings.json"

    payload = json.loads(expected.read_text(encoding="utf-8"))

    assert len(payload) == 4
    result = evaluate(diff, expected)
    assert result["recall"] == 1.0
