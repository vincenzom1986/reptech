from app.security.passwords import hash_password, verify_password
from app.security.tokens import new_token, hash_token


def test_password_hash_verify():
    h = hash_password("secret123")
    assert h != "secret123"
    assert verify_password("secret123", h) is True
    assert verify_password("wrong", h) is False


def test_hash_made_by_passlib_still_verifies():
    legacy = "$2b$12$o0v5N9GWPWeEwKZJ3qC23OWW77VFgZ0jMyE8QvclGaZhpMknp29eW"
    assert verify_password("correct horse battery staple", legacy) is True
    assert verify_password("wrong", legacy) is False


def test_long_password_truncates_like_passlib_and_bad_hash_is_false():
    long_pw = "a" * 100
    h = hash_password(long_pw)
    assert verify_password(long_pw, h) is True
    assert verify_password("a" * 72, h) is True
    assert verify_password("not-a-bcrypt-hash", "garbage") is False


def test_token_hash_deterministic():
    plain, h = new_token()
    assert len(plain) > 20 and h == hash_token(plain)
