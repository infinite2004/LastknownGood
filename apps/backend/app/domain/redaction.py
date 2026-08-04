"""Secret detection/redaction and safe file naming.

Applied to every excerpt (serial logs, firmware snippets, notes) before it is
included in AI diagnostic context, and to every uploaded evidence filename.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import PurePosixPath, PureWindowsPath

REDACTED = "[REDACTED]"

_SECRET_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),                      # OpenAI/Anthropic-style keys
    re.compile(r"sk-ant-[A-Za-z0-9_-]{16,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),                           # AWS access key
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),                       # GitHub token
    re.compile(r"gho_[A-Za-z0-9]{20,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),               # Slack token
    re.compile(r"AIza[0-9A-Za-z_-]{30,}"),                     # Google API key
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}"),
    re.compile(r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|token|psk|wifi[_-]?pass\w*)\b\s*[:=]\s*[\"']?[^\s\"']{4,}[\"']?"),
    re.compile(r"(?i)eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"),  # JWT
]


def redact_secrets(text: str) -> tuple[str, int]:
    """Return (redacted_text, number_of_redactions)."""
    count = 0
    for pattern in _SECRET_PATTERNS:
        text, hits = pattern.subn(REDACTED, text)
        count += hits
    return text, count


def redact_lines(lines: list[str]) -> tuple[list[str], int]:
    total = 0
    output: list[str] = []
    for line in lines:
        redacted, hits = redact_secrets(line)
        total += hits
        output.append(redacted)
    return output, total


def sanitize_filename(name: str, *, max_length: int = 120) -> str:
    """Strip directory components, control characters, and unsafe characters."""
    # Take only the final path component under both path conventions.
    name = PureWindowsPath(PurePosixPath(name).name).name
    name = unicodedata.normalize("NFKC", name)
    name = "".join("_" if unicodedata.category(char)[0] == "C" else char for char in name)
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .")
    if not name:
        name = "file"
    if len(name) > max_length:
        stem, dot, suffix = name.rpartition(".")
        if dot and len(suffix) <= 12:
            name = stem[: max_length - len(suffix) - 1].rstrip(" .") + "." + suffix
        else:
            name = name[:max_length]
    return name


def is_within_directory(base: str, target: str) -> bool:
    """Path-traversal guard: is ``target`` inside ``base`` after resolution?"""
    from pathlib import Path

    base_path = Path(base).resolve()
    target_path = Path(target).resolve()
    return base_path == target_path or base_path in target_path.parents
