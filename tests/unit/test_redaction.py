"""Tests for secret-safe JSONL data."""

from reviewer.logging_utils import redact_object, redact_secrets


def test_redacts_common_secret_formats() -> None:
    text = (
        "AWS_KEY=AKIAIOSFODNN7EXAMPLE "
        'api_key="secret-value" '
        "password=topsecret "
        "ghp_abcdefghijklmnopqrstuvwxyz123456"
    )

    redacted = redact_secrets(text)

    assert "AKIAIOSFODNN7EXAMPLE" not in redacted
    assert "secret-value" not in redacted
    assert "topsecret" not in redacted
    assert "ghp_" not in redacted
    assert redacted.count("[REDACTED]") >= 3


def test_recursive_redaction_handles_nested_structures() -> None:
    redacted = redact_object(
        {
            "message": "password=swordfish",
            "items": ["ghp_abcdefghijklmnopqrstuvwxyz123456"],
        }
    )

    assert "swordfish" not in str(redacted)
    assert "ghp_" not in str(redacted)
