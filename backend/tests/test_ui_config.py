"""Help online configurabile (RNF-ACC-OBB-003), controlli sui campi (RNF-ACC-OBB-005),
messaggi in italiano (RNF-ACC-OBB-004)."""
import pytest

from app.api.deps import AuthCtx, get_current_user
from app.help.defaults import AUDIENCES, DEFAULTS, SECTION_LABEL
from app.main import app
from app.models import Organization, User
from app.reptech import field_rules as fr


def _as(role, org_id, uid=2):
    u = User(id=uid, org_id=org_id, email=f"{role}{uid}@t.io", password_hash="x", name=role.title(), role=role,
             email_verified=True)
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=u, org_id=org_id, role=role)


# --- help online ------------------------------------------------------------------------------

def test_every_section_has_default_help_in_italian():
    for sec in SECTION_LABEL:
        assert any((sec, a) in DEFAULTS for a in AUDIENCES), sec
    assert all(d["title"] and d["body"] for d in DEFAULTS.values())


def test_help_visibility_by_role(client, db_org_id):
    sup = client.get("/help/dati").json()
    assert sup["editable"] and {e["audience"] for e in sup["entries"]} == {"tutti", "supervisor"}
    _as("member", db_org_id)
    usr = client.get("/help/dati").json()
    assert not usr["editable"] and {e["audience"] for e in usr["entries"]} == {"tutti"}
    assert client.get("/help/rt-monitor").json()["entries"] == []              # solo per il Supervisor
    assert client.put("/help/dati/tutti", json={"title": "x", "body": "y"}).status_code == 403
    assert client.get("/help/boh").status_code == 404


def test_supervisor_edits_and_resets_help_per_org(client, db, db_org_id):
    r = client.put("/help/rt-social/utente", json={"title": "Guida utenti", "body": "Primo paragrafo.\n\n- punto"})
    assert r.status_code == 200
    e = {x["audience"]: x for x in r.json()["entries"]}
    assert e["utente"]["customized"] and e["utente"]["title"] == "Guida utenti" and not e["utente"]["has_default"]
    _as("member", db_org_id)
    assert "Guida utenti" in [x["title"] for x in client.get("/help/rt-social").json()["entries"]]
    other = Organization(name="Altra")
    db.add(other)
    db.commit()
    _as("member", other.id, uid=3)                                              # altra organizzazione: non la vede
    assert "Guida utenti" not in [x["title"] for x in client.get("/help/rt-social").json()["entries"]]
    _as("owner", db_org_id, uid=1)
    left = client.delete("/help/rt-social/utente").json()["entries"]
    assert [x["audience"] for x in left] == ["tutti"]                          # nessun predefinito "utente": sparisce
    assert client.put("/help/rt-social/tutti", json={"title": " ", "body": "x"}).status_code == 422
    assert client.put("/help/rt-social/boh", json={"title": "a", "body": "b"}).status_code == 422


# --- controlli sui campi -----------------------------------------------------------------------

def test_validate_rule_and_check_value():
    assert fr.validate_rule("report.anno", {"min": 2020, "max": 2030, "message": " Anno fuori periodo "}) == {
        "min": 2020, "max": 2030, "message": "Anno fuori periodo"}
    for bad in ({"min": 5, "max": 1}, {"pattern": "("}, {"boh": 1}, {"min": "tre"}, {"required": "sì"},
                {"allowed": "a,b"}):
        with pytest.raises(fr.RuleError):
            fr.validate_rule("contenuti.ricerca", bad)
    with pytest.raises(fr.RuleError):
        fr.validate_rule("campo.inventato", {})
    t = "contenuti.ricerca"
    assert fr.check_value(t, "a", {"min": 2}) == "«Ricerca nei contenuti» deve contenere almeno 2 caratteri."
    assert fr.check_value(t, "", {"required": True}) == "«Ricerca nei contenuti» è obbligatorio."
    assert fr.check_value(t, "", {"min": 2}) is None                             # vuoto e facoltativo: ok
    assert fr.check_value(t, "abc", {"pattern": "[a-z]+"}) is None
    assert fr.check_value(t, "abc1", {"pattern": "[a-z]+", "message": "Solo lettere"}) == "Solo lettere"
    assert fr.check_value("report.anno", 2025.5, {}) == "«Anno del report» deve essere un numero intero."
    assert fr.check_value("report.anno", 1999, {"min": 2000}) == "«Anno del report» deve essere almeno 2000."
    assert fr.check_value("fonti.url", "ftp://x", {"pattern": r"https?://\S+"}) is not None
    assert fr.check_value("contenuti.ricerca", "truffe", {"allowed": ["truffe", "conti"]}) is None


@pytest.fixture
def rt(client):
    return client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]


def test_rules_are_enforced_by_the_server_with_the_configured_message(client, db_org_id, rt):
    rules = {r["field"]: r for r in client.get(f"/projects/{rt}/reptech/field-rules").json()}
    assert rules["contenuti.ricerca"]["rule"] == {"min": 2, "max": 100} and not rules["contenuti.ricerca"]["customized"]
    r = client.get(f"/projects/{rt}/reptech/mentions", params={"search": "a"})
    assert r.status_code == 422 and r.json()["detail"] == "«Ricerca nei contenuti» deve contenere almeno 2 caratteri."
    assert client.get(f"/projects/{rt}/reptech/mentions", params={"search": "ab"}).status_code == 200
    assert client.get(f"/projects/{rt}/reptech/mentions", params={"keyword": "a"}).status_code == 200   # parola chiave da elenco: nessun controllo
    # il Supervisor cambia la regola e il messaggio
    out = client.put(f"/projects/{rt}/reptech/field-rules/report.anno",
                     json={"min": 2024, "max": 2026, "message": "Sono disponibili solo gli anni 2024-2026"})
    assert out.status_code == 200 and next(x for x in out.json() if x["field"] == "report.anno")["customized"]
    r = client.get(f"/projects/{rt}/reptech/reports/classifica", params={"format": "csv", "year": 2023})
    assert r.status_code == 422 and r.json()["detail"] == "Sono disponibili solo gli anni 2024-2026"
    r = client.get(f"/projects/{rt}/reptech/home", params={"score_min": -0.5, "score_max": 0.5})
    assert r.status_code == 200
    client.put(f"/projects/{rt}/reptech/field-rules/filtri.score_min", json={"min": 0, "message": "Solo score positivi"})
    assert client.get(f"/projects/{rt}/reptech/social", params={"score_min": -0.5}).json()["detail"] == "Solo score positivi"
    assert client.put(f"/projects/{rt}/reptech/field-rules/report.anno", json={"min": 9, "max": 1}).status_code == 422
    # ripristino
    client.delete(f"/projects/{rt}/reptech/field-rules/filtri.score_min")
    assert client.get(f"/projects/{rt}/reptech/social", params={"score_min": -0.5}).status_code == 200
    # un utente legge le regole ma non le cambia
    _as("member", db_org_id)
    assert client.get(f"/projects/{rt}/reptech/field-rules").status_code == 200
    assert client.put(f"/projects/{rt}/reptech/field-rules/report.anno", json={}).status_code == 403


def test_playground_and_sources_rules(client, rt):
    r = client.post(f"/projects/{rt}/reptech/playground/analyze", json={"text": "ok", "analysis": "tone"})
    assert r.status_code == 422 and "almeno 3 caratteri" in r.json()["detail"]
    client.put(f"/projects/{rt}/reptech/field-rules/fonti.intervallo_minuti", json={"min": 60, "max": 1440})
    body = {"kind": "rss", "name": "x", "config": {"url": "https://esempio.it/feed"}, "interval_minutes": 2000}
    r = client.post(f"/projects/{rt}/sources", json=body)
    assert r.status_code == 422 and r.json()["detail"] == "«Intervallo della fonte automatica (minuti)» deve essere al massimo 1440."
    r = client.post(f"/projects/{rt}/sources", json={**body, "interval_minutes": 120, "config": {"url": "ftp://x"}})
    assert r.status_code == 422 and "formato richiesto" in r.json()["detail"]


def test_rules_deleted_with_project(client, db, rt):
    from app.models import FieldRule
    client.put(f"/projects/{rt}/reptech/field-rules/report.anno", json={"min": 2020})
    assert client.delete(f"/projects/{rt}").status_code == 204
    assert db.query(FieldRule).count() == 0


def test_validation_errors_are_in_italian(client, rt):
    r = client.get(f"/projects/{rt}/reptech/reports/ente", params={"year": "duemila"})
    assert r.status_code == 422
    assert r.json()["detail"].startswith("Dati non validi — «year»: deve essere un numero intero") and r.json()["errors"]


def test_free_text_search_in_mentions(client, db_engine, rt):
    from datetime import datetime, timezone
    from sqlalchemy.orm import sessionmaker
    from app.models import Dataset
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from tests.reptech_helpers import ENTI, TEMATICO, add, upload
    S = sessionmaker(bind=db_engine)
    with S() as db:
        ds = Dataset(project_id=rt, filename="s.csv")
        db.add(ds)
        db.commit()
        upload(db, rt, ENTI)
        upload(db, rt, TEMATICO, kind="tematico")
        at = datetime(2026, 5, 4, 9, tzinfo=timezone.utc)
        add(db, rt, ds.id, "@bancaxyz conto bloccato al 100%", author="a", at=at)
        add(db, rt, ds.id, "@bancaxyz app lenta", author="b", at=at)
        run_entities(db, rt)
        run_classification(db, rt, FakeReptechClassifier())
    get = lambda **p: client.get(f"/projects/{rt}/reptech/mentions", params={"kind": "posts", **p})
    assert [m["text"] for m in get(search="CONTO").json()] == ["@bancaxyz conto bloccato al 100%"]
    assert len(get(search="100%").json()) == 1 and get(search="%").status_code == 422      # troppo corta
    assert get(search="_x").json() == []                                                     # caratteri jolly letterali
    assert get(search="zz").headers["X-Total-Count"] == "0"
