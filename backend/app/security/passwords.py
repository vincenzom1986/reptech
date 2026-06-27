from passlib.context import CryptContext

_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")

_DUMMY_HASH = _ctx.hash("dummy-password-for-constant-time")


def dummy_verify() -> None:
    """Run a bcrypt verify against a throwaway hash to equalize timing when the user doesn't exist."""
    _ctx.verify("x", _DUMMY_HASH)


def hash_password(pw: str) -> str:
    return _ctx.hash(pw)


def verify_password(pw: str, hashed: str) -> bool:
    return _ctx.verify(pw, hashed)
