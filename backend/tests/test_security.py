import jwt
import pytest

from app.core import security


def test_password_hash_roundtrip():
    h = security.hash_password("S3cret!pass")
    assert h != "S3cret!pass" and h.startswith("$2")
    assert security.verify_password("S3cret!pass", h)
    assert not security.verify_password("wrong", h)


def test_hashes_are_salted():
    assert security.hash_password("same") != security.hash_password("same")


def test_token_roundtrip_and_revocation():
    tok, _ = security.create_access_token(7, "admin")
    payload = security.decode_token(tok)
    assert payload["sub"] == "7" and payload["role"] == "admin"
    security.revoke_token(payload)
    with pytest.raises(jwt.PyJWTError):
        security.decode_token(tok)


def test_tampered_token_rejected():
    tok, _ = security.create_access_token(1, "user")
    with pytest.raises(jwt.PyJWTError):
        security.decode_token(tok[:-3] + "abc")
