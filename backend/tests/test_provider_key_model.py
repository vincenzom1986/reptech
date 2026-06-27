from app.models import ProviderKey


def test_provider_key_persists(db_engine, db_org_id):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=db_engine)
    db = Session()
    db.add(ProviderKey(org_id=db_org_id, provider="anthropic", encrypted_key="gAAAtoken"))
    db.commit()
    row = db.query(ProviderKey).filter(ProviderKey.org_id == db_org_id, ProviderKey.provider == "anthropic").first()
    assert row is not None
    assert row.encrypted_key == "gAAAtoken"
    db.close()
