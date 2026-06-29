from sqlalchemy import create_engine, text
from app.db import Base
from app import models  # noqa: F401
from app.migrations_support import backfill_is_duplicate


def _engine():
    e = create_engine("sqlite://"); Base.metadata.create_all(e); return e


def test_backfill_marks_single_author_cluster_idempotent():
    e = _engine()
    with e.begin() as c:
        c.execute(text("INSERT INTO organizations (name) VALUES ('O')"))
        c.execute(text("INSERT INTO projects (name, org_id) VALUES ('P', 1)"))
        for i in range(6):  # 6 copie stesso autore+testo (>=5)
            c.execute(text("INSERT INTO mentions (project_id, author_handle, text) VALUES (1,'promo','compra ora')"))
        c.execute(text("INSERT INTO mentions (project_id, author_handle, text) VALUES (1,'tizio','altro testo')"))
    with e.begin() as c:
        n1 = backfill_is_duplicate(c)
    with e.connect() as c:
        dups = c.execute(text("SELECT count(*) FROM mentions WHERE is_duplicate IS TRUE")).scalar()
        kept = c.execute(text("SELECT count(*) FROM mentions WHERE is_duplicate IS NOT TRUE")).scalar()
    assert dups == 5 and kept == 2   # 6 copie → 5 duplicate + 1 tenuta; +1 testo unico
    with e.begin() as c:
        n2 = backfill_is_duplicate(c)
    assert n1 == 5 and n2 == 5   # idempotente nel RISULTATO (ricalcolo deterministico)
