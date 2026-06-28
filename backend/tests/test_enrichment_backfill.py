import json
from sqlalchemy import create_engine, text
from app.db import Base
from app import models  # noqa: F401
from app.migrations_support import backfill_enrichment_from_raw


def _engine():
    e = create_engine("sqlite://"); Base.metadata.create_all(e); return e


def test_backfill_populates_and_is_idempotent():
    e = _engine()
    with e.begin() as c:
        c.execute(text("INSERT INTO organizations (name) VALUES ('O')"))
        c.execute(text("INSERT INTO projects (name, org_id) VALUES ('P', 1)"))
        raw = json.dumps({"Spam": "false", "SenderInfluencerScore": "73.2", "Domain": "news.it", "SenderGender": "female"})
        c.execute(text("INSERT INTO mentions (project_id, raw) VALUES (1, :r)"), {"r": raw})
    n1 = 0
    with e.begin() as c:
        n1 = backfill_enrichment_from_raw(c)
    with e.connect() as c:
        row = c.execute(text("SELECT spam, influencer_score, domain, gender FROM mentions")).first()
    assert row[0] == 0  # False (SQLite bool→0)
    assert abs(row[1] - 73.2) < 1e-6
    assert row[2] == "news.it"
    assert row[3] == "female"
    with e.begin() as c:
        n2 = backfill_enrichment_from_raw(c)  # idempotente
    assert n1 == 1 and n2 == 0
