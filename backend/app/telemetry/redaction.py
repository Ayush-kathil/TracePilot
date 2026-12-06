"""Sensitive data redaction pipeline for telemetry logs, spans, and attributes."""

import re
from dataclasses import dataclass, field
from typing import Any

DEFAULT_SENSITIVE_KEYS = re.compile(
    r"(password|passwd|pwd|secret|token|api_?key|access_?key|private_?key|"
    r"authorization|cookie|credential|session_?id|dsn|connection_?string)",
    re.IGNORECASE,
)

_BEARER_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_API_KEY_PREFIX_PATTERN = re.compile(
    r"\b(?:sk-[A-Za-z0-9\-_]{8,}|ghp_[A-Za-z0-9]{12,}|AIza[0-9A-Za-z\-_]{16,})\b"
)
_DB_CONN_PATTERN = re.compile(
    r"((?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis|amqp)://[^:\s/]+:)([^@\s]+)(@)",
    re.IGNORECASE,
)
_KV_SECRET_PATTERN = re.compile(
    r"((?:password|passwd|secret|token|api_key|apikey)\s*[=:]\s*)([^\s,;\"']+)",
    re.IGNORECASE,
)
_EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


@dataclass(frozen=True)
class RedactionConfig:
    """Configurable rules for telemetry redaction."""

    redact_emails: bool = False
    replacement: str = "[REDACTED]"
    extra_patterns: tuple[re.Pattern[str], ...] = field(default_factory=tuple)


def redact_text(
    text: str, config: RedactionConfig | None = None
) -> tuple[str, bool]:
    """Redact sensitive tokens, connection strings, and secrets from a text string."""
    cfg = config or RedactionConfig()
    redacted = text
    changed = False

    for pattern, repl in (
        (_BEARER_PATTERN, rf"\1{cfg.replacement}"),
        (_DB_CONN_PATTERN, rf"\1{cfg.replacement}\3"),
        (_KV_SECRET_PATTERN, rf"\1{cfg.replacement}"),
        (_API_KEY_PREFIX_PATTERN, cfg.replacement),
    ):
        updated, count = pattern.subn(repl, redacted)
        if count > 0:
            redacted = updated
            changed = True

    if cfg.redact_emails:
        updated, count = _EMAIL_PATTERN.subn(cfg.replacement, redacted)
        if count > 0:
            redacted = updated
            changed = True

    for custom in cfg.extra_patterns:
        updated, count = custom.subn(cfg.replacement, redacted)
        if count > 0:
            redacted = updated
            changed = True

    return redacted, changed


def redact_mapping(
    data: dict[str, Any], config: RedactionConfig | None = None
) -> tuple[dict[str, Any], bool]:
    """Recursively redact sensitive keys and string values in a JSON-like mapping."""
    cfg = config or RedactionConfig()
    any_redacted = False
    result: dict[str, Any] = {}

    for key, value in data.items():
        if DEFAULT_SENSITIVE_KEYS.search(str(key)):
            result[key] = cfg.replacement
            any_redacted = True
        else:
            cleaned, changed = _redact_value(value, cfg)
            result[key] = cleaned
            if changed:
                any_redacted = True

    return result, any_redacted


def _redact_value(value: Any, cfg: RedactionConfig) -> tuple[Any, bool]:
    if isinstance(value, str):
        return redact_text(value, cfg)
    if isinstance(value, dict):
        return redact_mapping(value, cfg)
    if isinstance(value, list):
        items: list[Any] = []
        any_changed = False
        for item in value:
            cleaned, changed = _redact_value(item, cfg)
            items.append(cleaned)
            if changed:
                any_changed = True
        return items, any_changed
    return value, False
