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


def test_backfill_dup_cluster_key_populates_and_idempotent():
    from app.metrics.dedup import dup_cluster_key
    from app.migrations_support import backfill_dup_cluster_key
    e = _engine()
    with e.begin() as c:
        c.execute(text("INSERT INTO organizations (name) VALUES ('O')"))
        c.execute(text("INSERT INTO projects (name, org_id) VALUES ('P', 1)"))
        for _ in range(3):
            c.execute(text("INSERT INTO mentions (project_id, author_handle, text) VALUES (1,'promo','compra ora')"))
        c.execute(text("INSERT INTO mentions (project_id, author_handle, text) VALUES (1,'x','')"))  # testo vuoto
    with e.begin() as c:
        n1 = backfill_dup_cluster_key(c)
    with e.connect() as c:
        keys = [r[0] for r in c.execute(text("SELECT dup_cluster_key FROM mentions ORDER BY id")).fetchall()]
    assert n1 == 4
    assert keys[0] == keys[1] == keys[2] == dup_cluster_key("promo", "compra ora")
    assert keys[3] is None  # testo vuoto → NULL
    with e.begin() as c:
        n2 = backfill_dup_cluster_key(c)   # idempotente (ricalcolo deterministico)
    assert n2 == 4


def test_backfill_estimated_age_per_author_social_only():
    from app.migrations_support import backfill_estimated_age
    e = _engine()
    with e.begin() as c:
        c.execute(text("INSERT INTO organizations (name) VALUES ('O')"))
        c.execute(text("INSERT INTO projects (name, org_id) VALUES ('P', 1)"))
        for _ in range(2):
            c.execute(text("INSERT INTO mentions (project_id, author_handle, channel, text) "
                           "VALUES (1,'@teen','TikTok','ansia maturità raga')"))
        c.execute(text("INSERT INTO mentions (project_id, author_handle, channel, text) "
                       "VALUES (1,'@news','WEB','cronaca')"))
    with e.begin() as c:
        n1 = backfill_estimated_age(c)
    with e.connect() as c:
        teen = c.execute(text("SELECT DISTINCT estimated_age_band FROM mentions WHERE author_handle='@teen'")).fetchall()
        news = c.execute(text("SELECT estimated_age_band FROM mentions WHERE author_handle='@news'")).scalar()
    assert n1 == 2                      # 2 righe del teen aggiornate
    assert [r[0] for r in teen] == ["18-24"]
    assert news is None                 # canale news → non stimato
    with e.begin() as c:
        n2 = backfill_estimated_age(c)  # idempotente (ricalcolo deterministico)
    assert n2 == 2
