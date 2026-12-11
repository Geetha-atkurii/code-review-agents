"""Tests for finding merge and ranking behavior."""

from reviewer.coordinator import deduplicate_findings, format_review_comment
from reviewer.schemas import Category, Finding, ReviewReport, Severity, SkippedAgent


def finding(
    *,
    severity: Severity,
    confidence: float,
    message: str = "Issue.",
) -> Finding:
    return Finding(
        file="src/app.py",
        line=12,
        severity=severity,
        category=Category.SECURITY,
        message=message,
        confidence=confidence,
    )


def test_dedup_keeps_highest_severity_and_confidence() -> None:
    merged = deduplicate_findings(
        [
            finding(severity=Severity.MEDIUM, confidence=0.8),
            finding(severity=Severity.CRITICAL, confidence=0.6),
            finding(severity=Severity.CRITICAL, confidence=0.9, message="Better."),
        ]
    )

    assert len(merged) == 1
    assert merged[0].severity is Severity.CRITICAL
    assert merged[0].confidence == 0.9


def test_sort_is_severity_then_confidence() -> None:
    merged = deduplicate_findings(
        [
            finding(severity=Severity.HIGH, confidence=0.95),
            Finding(
                file="src/z.py",
                line=4,
                severity=Severity.CRITICAL,
                category=Category.QUALITY,
                message="Critical issue.",
                confidence=0.5,
            ),
            finding(severity=Severity.HIGH, confidence=0.99),
        ]
    )

    assert merged[0].severity is Severity.CRITICAL
    assert merged[1].confidence == 0.99


def test_markdown_report_has_summary_table_and_skipped_note() -> None:
    report = ReviewReport(
        pr_reference="acme/app#3",
        findings=[finding(severity=Severity.HIGH, confidence=0.95)],
        summary="Adds a new handler.",
        skipped_agents=[SkippedAgent(agent="Quality", reason="Provider timeout")],
    )

    comment = format_review_comment(report)

    assert "### Summary" in comment
    assert "| Severity | File | Line |" in comment
    assert "### Skipped checks" in comment
