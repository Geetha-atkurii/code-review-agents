"""Tests for the public review data models."""

import pytest
from pydantic import ValidationError

from reviewer.schemas import Category, Finding, Severity


def test_finding_accepts_valid_line_anchored_issue() -> None:
    finding = Finding(
        file="src/example.py",
        line=1,
        severity=Severity.HIGH,
        category=Category.SECURITY,
        message="Unsafe query construction.",
        confidence=0.9,
    )

    assert finding.line == 1
    assert finding.severity is Severity.HIGH


@pytest.mark.parametrize(
    "values",
    [
        {"line": 0},
        {"confidence": 1.1},
        {"file": "  "},
    ],
)
def test_finding_rejects_invalid_required_values(values: dict[str, object]) -> None:
    data: dict[str, object] = {
        "file": "src/example.py",
        "line": 4,
        "severity": "medium",
        "category": "quality",
        "message": "A finding.",
        "confidence": 0.5,
    }
    data.update(values)

    with pytest.raises(ValidationError):
        Finding.model_validate(data)
