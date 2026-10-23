import pytest
import sqlalchemy as sa
from sqlalchemy.orm import sessionmaker

from app.models.user_brandwatch_token import UserBrandwatchToken
from app.security.crypto import encrypt, decrypt


@pytest.fixture
def db(db_engine):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        # Enable FK constraints on SQLite (no-op on Postgres)
        try:
            s.execute(sa.text("PRAGMA foreign_keys=ON"))
        except Exception:
            pass
        yield s


@pytest.fixture
def user(db, db_org_id):
    from app.models import User
    from app.security.passwords import hash_password
    u = User(org_id=db_org_id, email="bw@test.com", name="BW Test", password_hash=hash_password("x"))
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def test_token_roundtrip(db, user):
    plain = "my-bw-token-abc123"
    row = UserBrandwatchToken(user_id=user.id, encrypted_token=encrypt(plain))
    db.add(row)
    db.commit()
    db.refresh(row)
    assert decrypt(row.encrypted_token) == plain


def test_token_cascade_delete(db, user):
    db.add(UserBrandwatchToken(user_id=user.id, encrypted_token=encrypt("x")))
    db.commit()
    db.delete(user)
    db.commit()
    assert db.query(UserBrandwatchToken).filter_by(user_id=user.id).first() is None
