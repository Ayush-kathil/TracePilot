"""Unit tests for security, password hashing, JWT tokens, and log redaction."""

import jwt
import pytest

from app.core.logging import redact_sensitive_value
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("Sup3rS3cretPass!")
    assert hashed != "Sup3rS3cretPass!"
    assert verify_password("Sup3rS3cretPass!", hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_access_and_refresh_tokens() -> None:
    access = create_access_token("user-123", ["sre"])
    refresh = create_refresh_token("user-123", ["sre"])

    decoded_access = decode_token(access, expected_type="access")
    assert decoded_access["sub"] == "user-123"
    assert decoded_access["roles"] == ["sre"]

    decoded_refresh = decode_token(refresh, expected_type="refresh")
    assert decoded_refresh["sub"] == "user-123"

    with pytest.raises(jwt.InvalidTokenError):
        decode_token(access, expected_type="refresh")


def test_sensitive_value_redaction() -> None:
    assert redact_sensitive_value("api_key", "secret123") == "[REDACTED]"
    assert redact_sensitive_value("authorization", "Bearer abc.def") == "[REDACTED]"
    assert (
        redact_sensitive_value("message", "Header Bearer mysecrettoken123 failed")
        == "Header Bearer [REDACTED] failed"
    )
    assert redact_sensitive_value("service", "checkout-api") == "checkout-api"
