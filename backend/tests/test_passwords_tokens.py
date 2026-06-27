from app.security.passwords import hash_password, verify_password
from app.security.tokens import new_token, hash_token


def test_password_hash_verify():
    h = hash_password("secret123")
    assert h != "secret123"
    assert verify_password("secret123", h) is True
    assert verify_password("wrong", h) is False


def test_token_hash_deterministic():
    plain, h = new_token()
    assert len(plain) > 20 and h == hash_token(plain)
