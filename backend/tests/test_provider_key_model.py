from app.models import ProviderKey


def test_provider_key_persists(db_engine):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=db_engine)
    db = Session()
    db.add(ProviderKey(provider="anthropic", encrypted_key="gAAAtoken"))
    db.commit()
    row = db.get(ProviderKey, "anthropic")
    assert row is not None
    assert row.encrypted_key == "gAAAtoken"
    db.close()
