"""Unit tests for hashing + security helpers."""
import pytest

from app.utils.hashing import sha256_hex
from app.utils.security import (
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_hash_password_roundtrip():
    h = hash_password("CorrectHorse9!")
    assert verify_password("CorrectHorse9!", h)
    assert not verify_password("WrongHorse9!", h)


def test_hash_password_rejects_short():
    with pytest.raises(ValueError):
        hash_password("short")


def test_jwt_roundtrip():
    tok = create_access_token("user-123", extra_claims={"email": "a@b.c"})
    payload = decode_token(tok)
    assert payload["sub"] == "user-123"
    assert payload["email"] == "a@b.c"
    assert payload["type"] == "access"


def test_sha256_stable_and_normalizing():
    a = sha256_hex("Hello World")
    b = sha256_hex("  hello   world  ")
    assert a == b
