from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.api import age as age_api


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, author_handle="@teen", channel="TikTok", text="ansia maturità"),
            Mention(project_id=p.id, author_handle="@teen", channel="TikTok", text="raga che ansia"),
            Mention(project_id=p.id, author_handle="@pro", channel="LinkedIn", text="nuovo incarico"),
            Mention(project_id=p.id, author_handle="@news", channel="WEB", text="cronaca del giorno"),
        ])
        s.commit(); return p.id


def test_estimate_per_author_social_only(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    # seam come il job sentiment: _spawn inline (sincrono) + _SESSION_FACTORY sul test engine
    monkeypatch.setattr(age_api, "_spawn", lambda target: target())
    monkeypatch.setattr(age_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    r = client.post(f"/projects/{pid}/age/estimate")
    assert r.status_code == 202
    assert r.json()["total"] == 2  # 2 autori social distinti (@teen, @pro); @news escluso
    db = sessionmaker(bind=db_engine)()
    bands = {m.author_handle: m.estimated_age_band for m in
             db.query(Mention).filter(Mention.project_id == pid).all()}
    assert bands["@teen"] == "18-24"          # entrambi i post del teen coerenti
    assert bands["@pro"] == "35-44"
    assert bands["@news"] is None             # canale news → non stimato
    db.close()
    st = client.get(f"/projects/{pid}/age/status").json()
    assert st["status"] == "done" and st["done"] == 2 and st["remaining"] == 0


def test_status_before_run(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    st = client.get(f"/projects/{pid}/age/status").json()
    assert st["status"] == "idle" and st["remaining"] == 2


def test_reimport_keeps_author_coherent(client, db_engine, db_org_id, monkeypatch):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush(); pid = p.id
        for _ in range(3):  # gia' stimati su Instagram
            s.add(Mention(project_id=pid, author_handle="@x", channel="Instagram",
                          text="ho preso il mutuo", estimated_age_band="25-34", age_confidence=0.9))
        for _ in range(2):  # nuovi post TikTok non stimati (band NULL)
            s.add(Mention(project_id=pid, author_handle="@x", channel="TikTok",
                          text="raga che ansia", estimated_age_band=None))
        s.commit()
    monkeypatch.setattr(age_api, "_spawn", lambda t: t())
    monkeypatch.setattr(age_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    r = client.post(f"/projects/{pid}/age/estimate")
    assert r.status_code == 202
    with S() as s:
        bands = {m.estimated_age_band for m in
                 s.query(Mention).filter(Mention.author_handle == "@x").all()}
    assert len(bands) == 1   # UNA sola banda per l'autore (coerenza), non due
