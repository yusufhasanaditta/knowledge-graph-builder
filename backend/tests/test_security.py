import json

import pytest

from app.security import audit
from app.security.auth import hash_password, verify_password
from app.security.crypto import decrypt, encrypt
from app.security.redaction import redact


@pytest.mark.parametrize(
    "text,kind",
    [
        ("mail me at priya.k@example.com", "EMAIL"),
        ("the staging api key is sk-test-51HxQ2abcdEFGhijk ok", "API_KEY"),
        ("ssn 123-45-6789", "SSN"),
        ("card 4111 1111 1111 1111 thanks", "CARD"),
        ("the password is hunter2!!", "SECRET"),
        ("call +1 415-555-0199 now", "PHONE"),
        ("token eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.abcdefghijk", "JWT"),
    ],
)
def test_redacts_sensitive(text, kind):
    r = redact(text)
    assert r.counts.get(kind, 0) >= 1, (text, r)
    assert f"[REDACTED:{kind}]" in r.text


@pytest.mark.parametrize(
    "text",
    [
        "Let's set the mobile launch date for October 15.",
        "Raise the rate limit to 1000 rpm per client.",
        "Version 2.5 ships in Q3 with 15 minute TTL.",
        "Card number 1234 5678 9012 3456 is not luhn valid",
    ],
)
def test_no_false_positives(text):
    r = redact(text)
    assert r.total == 0, r


def test_crypto_roundtrip_and_tamper():
    blob = encrypt(b"secret transcript", aad=b"x")
    assert decrypt(blob, aad=b"x") == b"secret transcript"
    assert b"secret" not in blob
    tampered = blob[:-1] + bytes([blob[-1] ^ 1])
    with pytest.raises(Exception):
        decrypt(tampered, aad=b"x")
    with pytest.raises(Exception):
        decrypt(blob, aad=b"other-file")


def test_password_hashing():
    h = hash_password("correct horse")
    assert verify_password("correct horse", h)
    assert not verify_password("wrong", h)
    assert "correct" not in h


def test_audit_chain_detects_tampering():
    audit.record("tester", "ws_test", "unit.test", "t1")
    audit.record("tester", "ws_test", "unit.test", "t2")
    ok, n = audit.verify()
    assert ok and n >= 2
    p = audit._path()
    lines = p.read_text(encoding="utf-8").splitlines()
    row = json.loads(lines[-1])
    row["actor"] = "attacker"
    lines[-1] = json.dumps(row)
    original = p.read_text(encoding="utf-8")
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        assert audit.verify()[0] is False
    finally:
        p.write_text(original, encoding="utf-8")
    assert audit.verify()[0]
