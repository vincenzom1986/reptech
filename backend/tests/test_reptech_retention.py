"""Conservazione, estrazione e cancellazione dei dati (RNF-PRIV-OBB-004)."""
import csv
import io
from datetime import datetime, timedelta, timezone

import pytest
from dateutil.relativedelta import relativedelta
from sqlalchemy.orm import sessionmaker

from app.api.deps import AuthCtx, get_current_user
from app.main import app
from app.models import (AuditEvent, Interlocution, Mention, MentionBrand, MentionEnrichment, MentionEntity,
                        MentionPrediction, MentionTheme, MetricsDaily, Project, RetentionPolicy, User)
from app.reptech import retention as rt
from tests.reptech_helpers import TEMATICO, add, make_project, upload

U = timezone.utc
NOW = datetime.now(U).replace(microsecond=0)
OLD = NOW - relativedelta(months=13)             # oltre 12 mesi: scaduto per la politica social di 12 mesi
CUT12 = NOW - relativedelta(months=12)


def _as(role, org_id, uid=2):
    u = User(id=uid, org_id=org_id, email=f"{role}{uid}@t.io", password_hash="x", name=role.title(), role=role,
             email_verified=True)
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=u, org_id=org_id, role=role)


def _events(db, event):
    db.expire_all()
    return [e for e in db.query(AuditEvent).order_by(AuditEvent.id) if e.event == event]


def _orphans(db) -> dict[str, int]:
    """Righe che puntano a mention che non esistono più (non devono essercene)."""
    alive = {i for (i,) in db.query(Mention.id)}
    out = {}
    for name, model in (("enrichment", MentionEnrichment), ("entity", MentionEntity), ("prediction", MentionPrediction),
                        ("theme", MentionTheme), ("brand", MentionBrand)):
        out[name] = sum(1 for (m,) in db.query(model.mention_id) if m not in alive)
    il = db.query(Interlocution).all()
    il_ids = {x.id for x in il}
    out["interlocution"] = sum(1 for x in il if x.mention_id not in alive
                               or (x.response_mention_id and x.response_mention_id not in alive)
                               or (x.outcome_mention_id and x.outcome_mention_id not in alive)
                               or (x.reiteration_of and x.reiteration_of not in il_ids))
    return out


@pytest.fixture
def seeded(db, db_org_id):
    """Progetto RepTech arricchito: una conversazione a cavallo del termine di 12 mesi, articoli vecchi
    e recenti, un contenuto senza data e un secondo progetto con contenuti vecchi."""
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions

    pid, ds = make_project(db, db_org_id)
    upload(db, pid, apply_now=True)
    upload(db, pid, TEMATICO, kind="tematico", apply_now=True)
    q_old = add(db, pid, ds, "@bancaxyz conto bloccato, aiuto", author="anna", external_id="A1",
                at=CUT12 - timedelta(days=2))
    r_old = add(db, pid, ds, "@anna ci scriva in DM", author="bancaxyz", parent_external_id="A1",
                at=CUT12 - timedelta(days=2) + timedelta(hours=1))
    q_new = add(db, pid, ds, "@bancaxyz ancora conto bloccato!", author="anna",       # reiterazione di q_old
                at=CUT12 + timedelta(days=2))
    q_abc = add(db, pid, ds, "Banca ABC conto bloccato da giorni", author="bruno", at=NOW - timedelta(days=20))
    r_abc = add(db, pid, ds, "@bruno ci dispiace, verifichiamo", author="banca_abc", at=NOW - timedelta(days=19))
    news_old = add(db, pid, ds, "Banca XYZ multata dall'autorità", author="Il Giornale", channel="news",
                   title="Multa a Banca XYZ", at=NOW - relativedelta(months=30))
    news_new = add(db, pid, ds, "Banca XYZ apre nuove filiali", author="Il Giornale", channel="News ",
                   title="Nuove filiali", at=NOW - relativedelta(months=6))
    undated = add(db, pid, ds, "Banca XYZ senza data", author="carla", at=None)
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "bloccato" in it.text_masked else ("neutro", (), False)))
    run_interlocutions(db, pid)
    db.add_all([MentionTheme(project_id=pid, mention_id=q_old, theme_id="t1", tax_ref=1),
                MentionBrand(project_id=pid, mention_id=q_old, brand_key="xyz"),
                MentionTheme(project_id=pid, mention_id=q_new, theme_id="t1", tax_ref=1)])
    db.commit()

    other = Project(name="Altro", kind="reptech", org_id=db_org_id)
    db.add(other)
    db.commit()
    other_old = add(db, other.id, None, "@bancaxyz vecchio post", author="dario", at=OLD)
    return {"pid": pid, "other": other.id, "other_old": other_old, "q_old": q_old, "r_old": r_old, "q_new": q_new,
            "q_abc": q_abc, "r_abc": r_abc, "news_old": news_old, "news_new": news_new, "undated": undated}


# --- validazione e calcoli puri -----------------------------------------------------------------

def test_validate_months():
    assert rt.validate_months("social_months", None) is None
    assert rt.validate_months("social_months", "") is None
    assert rt.validate_months("social_months", 1) == 1 and rt.validate_months("news_months", 120) == 120
    assert rt.validate_months("news_months", 24.0) == 24 and rt.validate_months("news_months", " 36 ") == 36
    for bad in (0, 121, -3, 1.5, "tre", True, [12]):
        with pytest.raises(rt.RetentionError) as exc:
            rt.validate_months("social_months", bad)
        assert "tra 1 e 120" in str(exc.value) and "Contenuti social" in str(exc.value)


def test_cutoff_calendar_months():
    assert rt.cutoff(datetime(2026, 3, 31, tzinfo=U), 1) == datetime(2026, 2, 28, tzinfo=U)
    assert rt.cutoff(datetime(2026, 9, 30, 12, tzinfo=U), 12) == datetime(2025, 9, 30, 12, tzinfo=U)


def test_preview_counts_by_kind(db, seeded):
    pv = rt.preview(db, seeded["pid"], 12, 24, now=NOW)
    # social scaduti: domanda e risposta vecchie; news: l'articolo di 30 mesi fa. Senza data: mai.
    assert (pv["social"]["count"], pv["news"]["count"], pv["total"]) == (2, 1, 3)
    assert pv["social"]["months"] == 12 and pv["social"]["cutoff"].startswith(CUT12.date().isoformat())
    none = rt.preview(db, seeded["pid"], None, None, now=NOW)
    assert none["total"] == 0 and none["news"]["cutoff"] is None
    # il canale "News " (spazi, maiuscole) è un articolo, come in source_type_of
    assert rt.preview(db, seeded["pid"], None, 1, now=NOW)["news"]["count"] == 2


# --- cancellazione per scadenza ------------------------------------------------------------------

def test_apply_policy_purges_expired_and_dependents(db, seeded):
    s = seeded
    il_new = db.query(Interlocution).filter_by(mention_id=s["q_new"]).one()
    assert il_new.reiteration_of is not None                         # prima: reiterazione della vecchia
    policy = RetentionPolicy(project_id=s["pid"], social_months=12, news_months=24)
    db.add(policy)
    db.commit()
    project = db.get(Project, s["pid"])
    res = rt.apply_policy(db, project, policy, now=NOW)
    assert (res["social"], res["news"], res["deleted"], res["status"]) == (2, 1, 3, "ok")

    db.expire_all()
    left = {i for (i,) in db.query(Mention.id).filter(Mention.project_id == s["pid"])}
    assert left == {s["q_new"], s["q_abc"], s["r_abc"], s["news_new"], s["undated"]}
    assert db.get(Mention, s["other_old"]) is not None               # altro progetto intatto
    assert _orphans(db) == {k: 0 for k in ("enrichment", "entity", "prediction", "theme", "brand", "interlocution")}
    assert db.query(MentionTheme).filter_by(mention_id=s["q_new"]).count() == 1        # righe dei recenti intatte
    il_new = db.query(Interlocution).filter_by(mention_id=s["q_new"]).one()
    assert il_new.reiteration_of is None                              # niente riferimenti appesi
    # aggregato giornaliero ricostruito sulle righe rimaste
    assert sum(r.mention_count for r in db.query(MetricsDaily).filter_by(project_id=s["pid"])) == len(left)
    ev = _events(db, "data.retention_purge")
    assert len(ev) == 1 and ev[0].org_id == project.org_id and ev[0].user_id is None
    assert ev[0].detail["social"] == 2 and ev[0].detail["news"] == 1 and ev[0].detail["rows"]["mentions"] == 3
    db.expire_all()
    p = db.get(RetentionPolicy, policy.id)
    assert p.last_run_at is not None and p.last_run_result["deleted"] == 3
    # seconda esecuzione: nulla da cancellare, nessun nuovo evento
    assert rt.apply_policy(db, project, p, now=NOW)["deleted"] == 0
    assert len(_events(db, "data.retention_purge")) == 1


def test_purge_keeps_interlocution_whose_response_is_deleted(db, seeded):
    s = seeded
    before = db.query(Interlocution).filter_by(mention_id=s["q_abc"]).one()
    assert before.response_mention_id == s["r_abc"]
    project = db.get(Project, s["pid"])
    res = rt.delete_matching(db, project, [s["r_abc"]], {"social": 1, "news": 0, "total": 1})
    assert res["rows"]["mentions"] == 1
    db.expire_all()
    after = db.query(Interlocution).filter_by(mention_id=s["q_abc"]).one()
    assert after.response_mention_id is None and after.match_method == "none" and after.outcome is None
    assert _orphans(db)["interlocution"] == 0


def test_purge_clears_both_reiteration_fields_of_the_following_interlocution(db, seeded):
    s = seeded
    before = db.query(Interlocution).filter_by(mention_id=s["q_new"]).one()
    assert before.reiteration_of is not None and before.reiteration_same_topic is True
    # purge_ids direttamente: senza la ricostruzione di `after_purge`, che ricalcolerebbe i due campi
    assert rt.purge_ids(db, s["pid"], [s["q_old"]])["interlocutions"] == 1
    db.expire_all()
    after = db.query(Interlocution).filter_by(mention_id=s["q_new"]).one()
    assert after.reiteration_of is None and after.reiteration_same_topic is False


def test_purge_invalidates_panel_cache(client, db, seeded):
    pid = seeded["pid"]
    before = client.get(f"/projects/{pid}/reptech/entities").json()
    project = db.get(Project, pid)
    rt.delete_matching(db, project, [seeded["q_abc"]], {"social": 1, "news": 0, "total": 1})
    after = client.get(f"/projects/{pid}/reptech/entities").json()
    assert before != after


def test_busy_project_is_not_purged(db, seeded):
    from app.api import reptech_jobs as rj
    rj._JOBS[seeded["pid"]] = {"status": "running", "rerun": False}
    try:
        with pytest.raises(rt.ProjectBusy):
            rt.delete_matching(db, db.get(Project, seeded["pid"]), [seeded["q_old"]], {"social": 1, "news": 0, "total": 1})
    finally:
        rj._JOBS.clear()
    assert db.get(Mention, seeded["q_old"]) is not None


# --- job giornaliero -------------------------------------------------------------------------------

def test_run_due_isolates_failures(db_engine, db, db_org_id, seeded, monkeypatch):
    s = seeded
    db.add_all([RetentionPolicy(project_id=s["pid"], social_months=12),
                RetentionPolicy(project_id=s["other"], social_months=12)])
    db.commit()
    real = rt.apply_policy

    def flaky(sess, project, policy, now=None):
        if project.id == s["pid"]:
            raise RuntimeError("guasto simulato")
        return real(sess, project, policy, now)
    monkeypatch.setattr(rt, "apply_policy", flaky)
    out = rt.run_due(sessionmaker(bind=db_engine), NOW)
    assert out[s["pid"]]["status"] == "error" and out[s["other"]]["deleted"] == 1
    db.expire_all()
    assert db.get(Mention, s["other_old"]) is None and db.get(Mention, s["q_old"]) is not None
    fails = [e for e in _events(db, "data.retention_purge") if e.outcome == "fail"]
    assert len(fails) == 1 and fails[0].detail["project_id"] == s["pid"]


def test_scheduler_loop_with_fake_clock(db_engine, db, seeded, monkeypatch):
    db.add(RetentionPolicy(project_id=seeded["pid"], social_months=12))
    db.commit()
    clock = {"now": NOW}
    sleeps, runs = [], []

    def fake_sleep(sec):
        sleeps.append(sec)
        clock["now"] += timedelta(seconds=sec)
    real = rt.apply_policy
    monkeypatch.setattr(rt, "apply_policy", lambda *a, **k: runs.append(clock["now"]) or real(*a, **k))
    cycles = rt.scheduler_loop(sessionmaker(bind=db_engine), sleep=fake_sleep, clock=lambda: clock["now"],
                               first_delay=60, interval=6 * 3600, max_cycles=6)
    assert cycles == 6 and sleeps == [60] + [6 * 3600] * 5
    # controlli a +1', +6h, +12h, +18h, +24h, +30h: il progetto è trattato al primo e dopo 24 ore
    assert runs == [NOW + timedelta(seconds=60), NOW + timedelta(seconds=60 + 4 * 6 * 3600)]


def test_scheduler_loop_survives_errors(monkeypatch):
    calls = []

    def boom(factory, now):
        calls.append(now)
        raise RuntimeError("db giù")
    monkeypatch.setattr(rt, "run_due", boom)
    assert rt.scheduler_loop(None, sleep=lambda s: None, clock=lambda: NOW, max_cycles=3) == 3
    assert len(calls) == 3


# --- API: politica ----------------------------------------------------------------------------------

def test_policy_api_roles_and_validation(client, db, db_org_id, seeded):
    pid = seeded["pid"]
    base = f"/projects/{pid}/reptech/retention"
    r = client.get(base).json()
    assert r["social_months"] is None and r["news_months"] is None and r["editable"] and r["max_months"] == 120
    r = client.put(base, json={"social_months": 12, "news_months": None})
    assert r.status_code == 200 and r.json()["social_months"] == 12 and r.json()["updated_by"] == "Tester"
    ev = _events(db, "data.retention_policy")
    assert ev[-1].detail == {"project_id": pid, "social_months": 12, "news_months": None,
                             "before": {"social_months": None, "news_months": None}}
    for bad in ({"social_months": 0}, {"news_months": 121}, {"social_months": 2.5}, {"news_months": "tanti"}):
        r = client.put(base, json=bad)
        assert r.status_code == 422 and "tra 1 e 120" in r.json()["detail"]
    assert client.put(base, json={"social_months": "", "news_months": 24}).json()["social_months"] is None

    _as("member", db_org_id)                                         # RepTech User: legge, non modifica
    got = client.get(base).json()
    assert got["news_months"] == 24 and not got["editable"]
    assert client.get(f"{base}/preview").status_code == 200
    assert client.put(base, json={"social_months": 6}).status_code == 403
    assert client.get(f"{base}/export.csv").status_code == 403
    assert client.get(f"{base}/matching").status_code == 403
    assert client.post(f"{base}/delete", json={"confirm": True}).status_code == 403
    assert _events(db, "access.denied")


def test_policy_api_other_org_and_listening_project(client, db, db_org_id, seeded):
    from app.models import Organization
    other = Organization(name="Altra")
    db.add(other)
    db.commit()
    _as("owner", other.id, uid=9)
    assert client.get(f"/projects/{seeded['pid']}/reptech/retention").status_code == 404
    _as("owner", db_org_id, uid=1)
    lp, _ = make_project(db, db_org_id, kind="listening")
    assert client.get(f"/projects/{lp}/reptech/retention").status_code == 409


def test_preview_api_uses_draft_values(client, seeded):
    base = f"/projects/{seeded['pid']}/reptech/retention"
    assert client.get(f"{base}/preview").json()["total"] == 0                   # nessuna politica
    pv = client.get(f"{base}/preview", params={"social_months": "12", "news_months": "24"}).json()
    assert (pv["social"]["count"], pv["news"]["count"]) == (2, 1)
    assert client.get(f"{base}/preview", params={"social_months": "0"}).status_code == 422


def test_policy_removed_with_project(client, db, seeded):
    pid = seeded["pid"]
    client.put(f"/projects/{pid}/reptech/retention", json={"social_months": 12})
    assert client.delete(f"/projects/{pid}").status_code == 204
    db.expire_all()
    assert db.query(RetentionPolicy).filter_by(project_id=pid).count() == 0


# --- API: estrazione e cancellazione su richiesta -----------------------------------------------------

def _csv(resp):
    body = resp.content
    assert body.startswith("﻿".encode("utf-8"))
    return list(csv.reader(io.StringIO(body.decode("utf-8-sig")), delimiter=";"))


def test_export_csv_filters_and_audit(client, db, seeded):
    s = seeded
    base = f"/projects/{s['pid']}/reptech/retention"
    r = client.get(f"{base}/export.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = _csv(r)
    assert rows[0] == rt.EXPORT_COLUMNS and len(rows) == 1 + 8
    by_id = {int(x[0]): dict(zip(rows[0], x)) for x in rows[1:]}
    assert by_id[s["news_old"]]["tipo"] == "news" and by_id[s["news_old"]]["titolo"] == "Multa a Banca XYZ"
    q = by_id[s["q_old"]]
    assert (q["tipo"], q["autore"], q["ente"], q["nome_ente"], q["sentiment"], q["interlocuzione"]) == (
        "social", "anna", "xyz", "Banca XYZ S.p.A.", "negativo", "sì")
    news = _csv(client.get(f"{base}/export.csv", params={"kind": "news"}))
    assert {int(x[0]) for x in news[1:]} == {s["news_old"], s["news_new"]}
    day = (NOW - timedelta(days=19)).date().isoformat()
    one = _csv(client.get(f"{base}/export.csv", params={"date_from": day, "date_to": day}))
    assert [int(x[0]) for x in one[1:]] == [s["r_abc"]]
    abc = _csv(client.get(f"{base}/export.csv", params={"entity": "abc"}))
    assert {int(x[0]) for x in abc[1:]} == {s["q_abc"], s["r_abc"]}            # citato o autore
    ev = _events(db, "data.export")
    assert len(ev) == 4 and ev[0].detail["rows"] == 8 and ev[1].detail["kind"] == "news"
    assert client.get(f"{base}/export.csv", params={"kind": "boh"}).status_code == 422
    assert client.get(f"{base}/export.csv", params={"date_from": "2026-05-02", "date_to": "2026-05-01"}).status_code == 422
    assert client.get(f"{base}/export.csv", params={"date_from": "ieri"}).status_code == 422


def test_delete_on_request_requires_confirmation(client, db, seeded):
    s = seeded
    base = f"/projects/{s['pid']}/reptech/retention"
    m = client.get(f"{base}/matching", params={"entity": "abc"}).json()
    assert (m["social"], m["news"], m["total"]) == (2, 0, 2)
    r = client.post(f"{base}/delete", json={"entity": "abc"})
    assert r.status_code == 422 and "conferma" in r.json()["detail"]
    r = client.post(f"{base}/delete", json={"entity": "abc", "confirm": True, "expected_total": 5})
    assert r.status_code == 409
    assert db.get(Mention, s["q_abc"]) is not None and not _events(db, "data.delete")
    r = client.post(f"{base}/delete", json={"entity": "abc", "confirm": True, "expected_total": 2})
    assert r.status_code == 200 and (r.json()["social"], r.json()["news"], r.json()["total"]) == (2, 0, 2)
    assert r.json()["rows"]["mentions"] == 2
    db.expire_all()
    assert db.get(Mention, s["q_abc"]) is None and db.get(Mention, s["q_new"]) is not None
    assert _orphans(db) == {k: 0 for k in ("enrichment", "entity", "prediction", "theme", "brand", "interlocution")}
    ev = _events(db, "data.delete")
    assert len(ev) == 1 and ev[0].detail["entity"] == "abc" and ev[0].detail["social"] == 2
    assert ev[0].user_email == "test@test.io"


def test_delete_on_request_by_kind_and_dates(client, db, seeded):
    s = seeded
    base = f"/projects/{s['pid']}/reptech/retention"
    frm = (NOW - relativedelta(months=31)).date().isoformat()
    to = (NOW - relativedelta(months=29)).date().isoformat()
    r = client.post(f"{base}/delete", json={"kind": "news", "date_from": frm, "date_to": to, "confirm": True})
    assert r.json()["total"] == 1 and r.json()["news"] == 1
    db.expire_all()
    assert db.get(Mention, s["news_old"]) is None and db.get(Mention, s["news_new"]) is not None
    assert db.get(Mention, s["other_old"]) is not None


# --- tempi di intervento, risoluzione dell'ente e conferma dell'utente ---------------------------

def _tre_tempi(db, org_id):
    """Risposta di cortesia, poi invito in privato (intervento), poi «abbiamo risolto», poi «grazie»."""
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions

    pid, ds = make_project(db, org_id)
    upload(db, pid, apply_now=True)
    t = NOW - timedelta(days=30)
    ids = {"pid": pid,
           "q": add(db, pid, ds, "@bancaxyz conto bloccato, aiuto", author="anna", external_id="A1", at=t),
           "r": add(db, pid, ds, "@anna buongiorno, verifichiamo", author="bancaxyz", parent_external_id="A1",
                    external_id="R1", at=t + timedelta(hours=1)),
           "dm": add(db, pid, ds, "@anna ci scriva in DM", author="bancaxyz", at=t + timedelta(hours=3)),
           "ok": add(db, pid, ds, "@anna abbiamo risolto", author="bancaxyz", at=t + timedelta(days=1)),
           "grazie": add(db, pid, ds, "@bancaxyz grazie", author="anna", parent_external_id="R1",
                         at=t + timedelta(days=2))}
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "bloccato" in it.text_masked else ("positivo", (), False)))
    run_interlocutions(db, pid)
    return ids


def _tempi(db, mention_id):
    db.expire_all()
    i = db.query(Interlocution).filter_by(mention_id=mention_id).one()
    return (i.intervention_mention_id, i.intervention_at, i.intervention_minutes, i.entity_resolution_minutes,
            i.user_confirmation_minutes)


def test_purge_of_the_response_clears_the_three_times(db, db_org_id):
    s = _tre_tempi(db, db_org_id)
    assert _tempi(db, s["q"])[0] == s["dm"] and _tempi(db, s["q"])[2:] == (180.0, 1440.0, 2880.0)
    rt.purge_ids(db, s["pid"], [s["r"]])
    assert _tempi(db, s["q"]) == (None, None, None, None, None)


def test_purge_of_the_intervention_post_clears_the_three_times(db, db_org_id):
    s = _tre_tempi(db, db_org_id)
    rt.purge_ids(db, s["pid"], [s["dm"]])
    assert _tempi(db, s["q"]) == (None, None, None, None, None)
    i = db.query(Interlocution).filter_by(mention_id=s["q"]).one()
    assert i.response_mention_id == s["r"] and i.outcome == "positivo"       # risposta ed esito restano


def test_purge_of_the_outcome_post_clears_the_three_times(db, db_org_id):
    s = _tre_tempi(db, db_org_id)
    rt.purge_ids(db, s["pid"], [s["ok"]])
    assert _tempi(db, s["q"]) == (None, None, None, None, None)
