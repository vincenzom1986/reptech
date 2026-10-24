import bcrypt

# bcrypt ignores everything past 72 bytes; passlib used to truncate silently and
# bcrypt>=4.1 raises instead, so keep the old behaviour for existing passwords.
_MAX_BYTES = 72


def _prep(pw: str) -> bytes:
    return pw.encode("utf-8")[:_MAX_BYTES]


_DUMMY_HASH = bcrypt.hashpw(_prep("dummy-password-for-constant-time"), bcrypt.gensalt())


def dummy_verify() -> None:
    """Run a bcrypt verify against a throwaway hash to equalize timing when the user doesn't exist."""
    bcrypt.checkpw(_prep("x"), _DUMMY_HASH)


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(_prep(pw), bcrypt.gensalt()).decode("ascii")


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(_prep(pw), hashed.encode("ascii"))
    except ValueError:
        return False
