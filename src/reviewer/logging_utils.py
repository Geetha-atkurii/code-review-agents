"""JSON-lines tracing and secret redaction."""

import json
import re
import sys
from pathlib import Path
from typing import Any

_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}", re.I),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}", re.I),
    re.compile(r"\b(sk-(?:live-|test-)?[A-Za-z0-9]{20,})\b", re.I),
    re.compile(
        r"(?i)\b(api[_-]?key|password|passwd|secret|token)\b(\s*[=:]\s*)"
        r"[\"']?([^,\s\"';}]+)"
    ),
    re.compile(
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
        r".*?"
        r"-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        re.S,
    ),
]


def redact_secrets(value: str) -> str:
    """Replace common credential formats while preserving surrounding text."""
    redacted = value
    for pattern in _PATTERNS:
        if pattern.pattern.startswith("(?i)\\b(api"):
            redacted = pattern.sub(
                lambda match: f"{match.group(1)}{match.group(2)}[REDACTED]",
                redacted,
            )
        else:
            redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def redact_object(value: Any) -> Any:
    """Recursively redact strings in data sent to JSONL logs."""
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, dict):
        return {str(key): redact_object(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_object(item) for item in value]
    return value


class JsonlLogger:
    """Write redacted structured events to a file and optionally stderr."""

    def __init__(self, path: Path, *, mirror_stderr: bool = False) -> None:
        self.path = path
        self.mirror_stderr = mirror_stderr
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: dict[str, Any]) -> None:
        """Append one redacted JSON line."""
        safe_event = redact_object(event)
        line = json.dumps(safe_event, sort_keys=True, ensure_ascii=False)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        if self.mirror_stderr:
            print(line, file=sys.stderr)
