"""Helper condivisi dai test RepTech."""
import json
from datetime import datetime, timezone

from app.models import Dataset, Mention, Project
from app.reptech.dictionaries_store import store_upload

UTC = timezone.utc

ENTI = {"entities": [
    {"id": "xyz", "denominazione": "Banca XYZ S.p.A.", "account": {"x": ["bancaxyz"]}, "keyword": ["xyz bank"],
     "classificazione": "banca"},
    {"id": "abc", "denominazione": "Banca ABC", "account": {"x": ["banca_abc"]}, "classificazione": "banca"},
    {"id": "pay", "denominazione": "PayFast", "keyword": ["payfast"], "classificazione": "istituto di pagamento"},
]}
TEMATICO = {"topics": [
    {"id": "truffe", "name": "Truffe", "keywords": ["truffa", "truffato", "phishing", "sms falso"]},
    {"id": "app", "name": "App e home banking", "keywords": ["app", "home banking", "otp"]},
    {"id": "conti", "name": "Conti", "keywords": ["conto bloccato", "conto"]},
]}


def make_project(db, org_id, kind="reptech"):
    p = Project(name="RT", kind=kind, org_id=org_id)
    db.add(p)
    db.flush()
    ds = Dataset(project_id=p.id, filename="seed.csv")
    db.add(ds)
    db.commit()
    return p.id, ds.id


def upload(db, pid, obj=ENTI, kind="enti", when=datetime(2026, 1, 5, tzinfo=UTC), apply_now=False):
    return store_upload(db, pid, kind, f"{kind}.json", json.dumps(obj).encode(), None, None, now=when,
                        apply_now=apply_now)


def add(db, pid, dsid, text, author="utente1", channel="Twitter", at=datetime(2026, 5, 4, 9, tzinfo=UTC),
        **kw):
    m = Mention(project_id=pid, dataset_id=dsid, text=text, author_handle=author, channel=channel,
                published_at=at, **kw)
    db.add(m)
    db.commit()
    return m.id
