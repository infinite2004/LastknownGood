"""Secret redaction, filename sanitization, path traversal guards."""

from app.domain.redaction import REDACTED, is_within_directory, redact_lines, redact_secrets, sanitize_filename


def test_api_keys_redacted():
    text, count = redact_secrets("key: sk-ant-abc123def456ghi789jkl and AKIAABCDEFGHIJKLMNOP")
    assert REDACTED in text and "sk-ant" not in text and "AKIA" not in text and count >= 2


def test_wifi_password_redacted():
    text, count = redact_secrets('wifi_pass = "hunter2secret"')
    assert "hunter2secret" not in text and count == 1


def test_private_key_block_redacted():
    text, _ = redact_secrets("-----BEGIN RSA PRIVATE KEY-----\nMIIB\n-----END RSA PRIVATE KEY-----")
    assert "MIIB" not in text


def test_plain_serial_output_untouched():
    text, count = redact_secrets("BUSY = HIGH")
    assert text == "BUSY = HIGH" and count == 0


def test_redact_lines_counts():
    lines, count = redact_lines(["Boot OK", "token=abcd1234efgh"])
    assert lines[0] == "Boot OK" and REDACTED in lines[1] and count == 1


def test_filename_strips_traversal():
    assert "/" not in sanitize_filename("../../etc/passwd")
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("..\\..\\windows\\system32\\cmd.exe") == "cmd.exe"


def test_filename_strips_control_and_unsafe_chars():
    assert sanitize_filename("wiring\x00photo?.jpg") == "wiring_photo_.jpg"


def test_filename_never_empty():
    assert sanitize_filename("///") == "file"


def test_path_traversal_guard(tmp_path=None):
    import os
    import tempfile

    base = tempfile.mkdtemp()
    inside = os.path.join(base, "evidence", "photo.jpg")
    outside = os.path.join(base, "..", "escape.txt")
    assert is_within_directory(base, inside)
    assert not is_within_directory(base, outside)
