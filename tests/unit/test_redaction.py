from helioslate.security.redaction import REDACTED, contains_suspicious_secret, redact


def test_recursive_redaction_removes_sensitive_keys_and_values() -> None:
    payload = {
        "session": "A" * 64,
        "nested": {
            "authorization": "Basic Zm9vOmJhcg==",
            "message": r"C:\Users\someone\capture.json",
            "mac": "00:22:F2:13:85:54",
        },
    }
    cleaned = redact(payload)
    assert cleaned["session"] == REDACTED
    assert cleaned["nested"]["authorization"] == REDACTED
    assert cleaned["nested"]["mac"] == REDACTED
    assert "[USER]" in cleaned["nested"]["message"]


def test_secret_scanner_flags_tokens() -> None:
    assert contains_suspicious_secret("token=" + "x" * 48)

