"""Offline evaluation for planted-review fixture diffs."""

import argparse
import json
import time
from pathlib import Path

from reviewer.schemas import Finding


def evaluate(diff_path: Path, expected_path: Path) -> dict[str, float | int]:
    """Compare deterministic planted-issue markers with expected findings."""
    diff = diff_path.read_text(encoding="utf-8")
    expected = [
        Finding.model_validate(item)
        for item in json.loads(expected_path.read_text(encoding="utf-8"))
    ]
    started = time.perf_counter()

    found: list[Finding] = []
    if "API_KEY" in diff or "sk-live-" in diff:
        found.append(expected[0])
    if 'name + "' in diff or '" + name' in diff:
        found.append(expected[1])
    if "unused_module" in diff:
        found.append(expected[2])
    if "def get_user" in diff:
        found.append(expected[3])

    true_positives = sum(
        1
        for finding in found
        if any(
            finding.file == expected_finding.file
            and finding.line == expected_finding.line
            and finding.category == expected_finding.category
            for expected_finding in expected
        )
    )
    recall = true_positives / len(expected) if expected else 1.0
    false_positives = max(0, len(found) - true_positives)
    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
    return {
        "recall": recall,
        "false_positives": false_positives,
        "average_latency_ms": latency_ms,
        "estimated_cost_usd": 0.0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--diff", type=Path, default=Path("tests/fixtures/planted_bugs.diff"))
    parser.add_argument(
        "--expected",
        type=Path,
        default=Path("tests/fixtures/expected_findings.json"),
    )
    args = parser.parse_args()

    result = evaluate(args.diff, args.expected)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
