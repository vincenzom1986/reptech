from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.api import age as age_api


def _p(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.commit(); return p.id


def test_heuristic_job_sets_source_heuristic(client, db_engine, db_org_id, monkeypatch):
    pid = _p(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        s.add(Mention(project_id=pid, author_handle="@a", channel="TikTok", text="raga maturità"))
        s.commit()
    monkeypatch.setattr(age_api, "_spawn", lambda t: t())
    monkeypatch.setattr(age_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    client.post(f"/projects/{pid}/age/estimate")
    with S() as s:
        m = s.query(Mention).filter(Mention.author_handle == "@a").first()
        assert m.estimated_age_band == "18-24" and m.age_source == "heuristic"


def test_heuristic_job_skips_llm_authors(client, db_engine, db_org_id, monkeypatch):
    pid = _p(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        # autore già affinato dall'AI: 1 riga 'llm' (band 25-34) + 1 riga nuova NULL
        s.add(Mention(project_id=pid, author_handle="@ai", channel="Instagram", text="post vecchio",
                      estimated_age_band="25-34", age_confidence=0.8, age_source="llm"))
        s.add(Mention(project_id=pid, author_handle="@ai", channel="TikTok", text="raga",
                      estimated_age_band=None))
        s.commit()
    monkeypatch.setattr(age_api, "_spawn", lambda t: t())
    monkeypatch.setattr(age_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    client.post(f"/projects/{pid}/age/estimate")
    with S() as s:
        bands = {(m.estimated_age_band, m.age_source) for m in
                 s.query(Mention).filter(Mention.author_handle == "@ai").all()}
    # la riga 'llm' NON è sovrascritta; l'autore è saltato → la riga NULL resta NULL
    assert ("25-34", "llm") in bands
    assert all(src != "heuristic" for _, src in bands)


def test_run_job_rechecks_llm_author_before_overwrite(client, db_engine, db_org_id, monkeypatch):
    """Race col job LLM (age_llm.py, _JOBS separato): un autore diventa 'llm' DOPO che
    lo snapshot target_authors è stato materializzato (qui simulato monkeypatchando
    _target_filter per NON escludere gli autori 'llm' dallo snapshot). Senza un
    ri-controllo per-autore dentro il loop, l'euristica sovrascriverebbe (gratis) il
    lavoro LLM (pagato) -> l'autore 'llm' deve restare 'llm'."""
    pid = _p(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        s.add(Mention(project_id=pid, author_handle="@ai", channel="TikTok", text="raga",
                      estimated_age_band="25-34", age_confidence=0.9, age_source="llm"))
        s.commit()
    # simula la race: l'autore 'llm' finisce comunque nello snapshot (age_source non filtrato)
    monkeypatch.setattr(age_api, "_target_filter",
                        lambda q, project_id: q.filter(
                            Mention.project_id == project_id,
                            Mention.author_handle.isnot(None)))
    monkeypatch.setattr(age_api, "_spawn", lambda t: t())
    monkeypatch.setattr(age_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    client.post(f"/projects/{pid}/age/estimate")
    with S() as s:
        m = s.query(Mention).filter(Mention.author_handle == "@ai").first()
    assert (m.estimated_age_band, m.age_source) == ("25-34", "llm")  # NON sovrascritto
