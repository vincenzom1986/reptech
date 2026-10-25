"""PUT /themes/manual + GET /themes/status (AI opzionale F3, Task 2).

Il salvataggio manuale scrive SEMPRE una riga ProjectThemes nuova con la stessa forma JSON
del percorso AI; lo store mention_theme si ricalcola in background (seam `_spawn`, inline
nei test) e si invalida da solo (tax_ref + marker)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import sessionmaker

from app.api import themes as themes_api
from app.metrics import graph_cache
from app.metrics.theme_store import load_theme_assignments
from app.metrics.themes import assign_themes, text_signature
from app.models import AuditEvent, Mention, Organization, Project, ProjectThemes, User
from app.models import Session as DbSession

AI_TAX = [
    {"id": "consegne", "name": "Consegne", "description": "Spedizioni e ritardi",
     "keywords": ["consegna", "spedizione"]},
    {"id": "prezzi", "name": "Prezzi", "description": "Costi", "keywords": ["prezzo", "caro"]},
]
TEXTS = ["la consegna e' in ritardo", "prezzo troppo caro", "spedizione veloce e prezzo giusto",
         "nulla di che", "assistenza gentile", "rimborso mai arrivato", "consegna puntuale, assistenza ok",
         "c++ e e-commerce"]


def _seed(db_engine, org_id, *, ai=True):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Manual", org_id=org_id); s.add(p); s.flush()
        base = datetime(2026, 5, 1, 10, tzinfo=timezone.utc)
        for i, t in enumerate(TEXTS):
            s.add(Mention(project_id=p.id, text=t, text_sig=text_signature(t), sentiment=0.1 * (i - 3),
                          channel="Twitter" if i % 2 else "News", author_handle=f"@u{i}",
                          published_at=base + timedelta(days=i), reach=10 + i, engagement=float(i)))
        ai_id = None
        if ai:
            row = ProjectThemes(project_id=p.id, themes=AI_TAX, sample_size=8, model="anthropic/x",
                                meta={"generic_keywords_dropped": []})
            s.add(row); s.flush(); ai_id = row.id
        s.commit()
        return p.id, ai_id


MANUAL = {"themes": [
    {"id": "consegne", "name": "Consegne e corrieri", "keywords": ["consegna", "spedizione", "corriere"]},
    {"name": "Assistenza", "keywords": ["assistenza", "rimborso"]},
    {"name": "Tecnico", "keywords": ["c++", "e-commerce"]},
]}


def _put(client, pid, body=MANUAL):
    return client.put(f"/projects/{pid}/themes/manual", json=body)


def test_manual_save_creates_new_row_same_shape(client, db_engine, db_org_id, db):
    pid, ai_id = _seed(db_engine, db_org_id)
    r = _put(client, pid)
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"tax_id", "themes", "warnings", "rebuilding"}
    assert body["tax_id"] != ai_id
    row = db.get(ProjectThemes, body["tax_id"])
    assert row.model is None and row.sample_size is None
    assert row.meta["source"] == "manual" and row.meta["edited_from"] == ai_id
    assert isinstance(row.meta["warnings"], list)
    ai_keys = {k for t in AI_TAX for k in t}
    for t in row.themes:
        assert set(t) == ai_keys
    assert row.themes == body["themes"]


def test_manual_save_keeps_ai_row(client, db_engine, db_org_id, db):
    pid, ai_id = _seed(db_engine, db_org_id)
    assert _put(client, pid).status_code == 200
    db.expire_all()
    ai = db.get(ProjectThemes, ai_id)
    assert ai.themes == AI_TAX and ai.model == "anthropic/x"
    assert ai.meta == {"generic_keywords_dropped": []}
    latest = db.query(ProjectThemes).filter_by(project_id=pid).order_by(ProjectThemes.id.desc()).first()
    by_id = {t["id"]: t for t in latest.themes}
    # id e description conservati per il tema modificato; i nuovi prendono lo slug
    assert by_id["consegne"]["description"] == "Spedizioni e ritardi"
    assert by_id["consegne"]["name"] == "Consegne e corrieri"
    assert by_id["assistenza"]["description"] == ""
    assert db.query(ProjectThemes).filter_by(project_id=pid).count() == 2


def test_manual_save_without_previous_taxonomy(client, db_engine, db_org_id, db):
    pid, _ = _seed(db_engine, db_org_id, ai=False)
    r = _put(client, pid)
    assert r.status_code == 200, r.text
    row = db.get(ProjectThemes, r.json()["tax_id"])
    assert row.meta["edited_from"] is None


def test_manual_store_matches_oracle(client, db_engine, db_org_id, db, monkeypatch):
    pid, _ = _seed(db_engine, db_org_id)
    tax_id = _put(client, pid).json()["tax_id"]
    db.expire_all()
    row = db.get(ProjectThemes, tax_id)
    rows = [{"id": m.id, "text": m.text} for m in db.query(Mention).filter_by(project_id=pid)]
    by_theme, _ = assign_themes(rows, row.themes)
    oracle: dict[int, list[str]] = {}
    for tid, trows in by_theme.items():
        for r in trows:
            oracle.setdefault(r["id"], []).append(tid)
    store = load_theme_assignments(db, pid)
    assert {k: sorted(v) for k, v in store.items()} == {k: sorted(v) for k, v in oracle.items()}
    assert any("tecnico" in v for v in store.values())  # c++ / e-commerce: nessun errore regex

    valid = client.get(f"/projects/{pid}/themes")
    assert valid.status_code == 200
    # stesso endpoint sul percorso live (store indisponibile): risposta identica byte per byte
    graph_cache.panels.clear()
    db.get(ProjectThemes, tax_id).assignments_data_ver = None
    db.commit()
    monkeypatch.setattr(themes_api, "load_theme_assignments", lambda *a, **k: None)
    live = client.get(f"/projects/{pid}/themes")
    assert live.content == valid.content


def test_manual_save_invalidates_caches(client, db_engine, db_org_id):
    pid, _ = _seed(db_engine, db_org_id)
    before = client.get(f"/projects/{pid}/themes").json()
    assert {t["name"] for t in before["themes"]} == {"Consegne", "Prezzi"}
    lens_before = client.get(f"/projects/{pid}/lens/rows").json()
    assert "Consegne" in lens_before["themes"]
    assert _put(client, pid).status_code == 200
    after = client.get(f"/projects/{pid}/themes").json()
    assert {t["name"] for t in after["themes"]} == {"Consegne e corrieri", "Assistenza", "Tecnico"}
    assert after["meta"]["source"] == "manual" and after["meta"]["model"] is None
    assert after["meta"]["edited_from"] is not None
    lens_after = client.get(f"/projects/{pid}/lens/rows").json()
    assert set(lens_after["themes"]) == {"Consegne e corrieri", "Assistenza", "Tecnico"}
    assert any("Assistenza" in r["t"] for r in lens_after["rows"])


def test_get_themes_meta_source_for_ai_row(client, db_engine, db_org_id):
    pid, _ = _seed(db_engine, db_org_id)
    meta = client.get(f"/projects/{pid}/themes").json()["meta"]
    assert meta["source"] == "ai" and meta["edited_from"] is None


def test_manual_save_422_body(client, db_engine, db_org_id, db):
    pid, _ = _seed(db_engine, db_org_id)
    r = _put(client, pid, {"themes": [{"name": "", "keywords": ["ok"]},
                                      {"name": "B", "keywords": ["il"]}]})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail["message"], str) and detail["message"]
    codes = {e["code"] for e in detail["errors"]}
    assert "name_empty" in codes
    for e in detail["errors"]:
        assert set(e) == {"theme", "keyword", "code", "text"}
    # tutti i temi cancellati -> 422 (decisione: almeno un tema)
    r2 = _put(client, pid, {"themes": []})
    assert r2.status_code == 422 and r2.json()["detail"]["errors"][0]["code"] == "no_themes"
    r3 = client.put(f"/projects/{pid}/themes/manual", json={})
    assert r3.status_code == 422 and r3.json()["detail"]["errors"][0]["code"] == "no_themes"
    assert db.query(ProjectThemes).filter_by(project_id=pid).count() == 1  # nulla salvato


def test_manual_save_warnings_short_word(client, db_engine, db_org_id, db):
    pid, _ = _seed(db_engine, db_org_id)
    r = _put(client, pid, {"themes": [{"name": "Iva", "keywords": ["iva", "fattura"]}]})
    assert r.status_code == 200, r.text
    w = r.json()["warnings"]
    assert {"theme_id": "iva", "keyword": "iva", "code": "short"} in w
    assert db.get(ProjectThemes, r.json()["tax_id"]).meta["warnings"] == w


def test_manual_save_audit_event(client, db_engine, db_org_id, db):
    pid, ai_id = _seed(db_engine, db_org_id)
    tax_id = _put(client, pid).json()["tax_id"]
    ev = db.query(AuditEvent).filter_by(event="themes.manual_save").all()
    assert len(ev) == 1
    d = ev[0].detail
    assert d == {"project_id": pid, "tax_id": tax_id, "themes": 3, "keywords": 7, "edited_from": ai_id}
    dumped = str(d)
    assert "corriere" not in dumped and "Assistenza" not in dumped  # nessun testo/parola
    from app.security.audit import EVENT_LABEL
    assert EVENT_LABEL["themes.manual_save"] == "Temi modificati a mano"


def test_status_rebuilding_flag(client, db_engine, db_org_id, monkeypatch):
    pid, _ = _seed(db_engine, db_org_id)
    st = client.get(f"/projects/{pid}/themes/status").json()
    assert st["has_taxonomy"] is True and st["source"] == "ai"

    monkeypatch.setattr(themes_api, "_spawn", lambda target: None)  # job mai eseguito
    r = _put(client, pid)
    assert r.json()["rebuilding"] is True
    st = client.get(f"/projects/{pid}/themes/status").json()
    assert st == {"has_taxonomy": True, "source": "manual", "store_valid": False, "rebuilding": True}

    monkeypatch.setattr(themes_api, "_spawn", lambda target: target())
    themes_api._REBUILDING.clear()
    r = _put(client, pid)
    assert r.json()["rebuilding"] is False
    st = client.get(f"/projects/{pid}/themes/status").json()
    assert st == {"has_taxonomy": True, "source": "manual", "store_valid": True, "rebuilding": False}


def test_status_without_taxonomy(client, db_engine, db_org_id):
    pid, _ = _seed(db_engine, db_org_id, ai=False)
    st = client.get(f"/projects/{pid}/themes/status").json()
    assert st == {"has_taxonomy": False, "source": None, "store_valid": False, "rebuilding": False}


def test_rebuild_job_skips_superseded_taxonomy(client, db_engine, db_org_id, db, monkeypatch):
    """Due salvataggi ravvicinati: il job della prima riga esce senza toccare lo store,
    quello della seconda lo ricostruisce; nessun doppione."""
    pid, _ = _seed(db_engine, db_org_id)
    jobs = []
    monkeypatch.setattr(themes_api, "_spawn", lambda target: jobs.append(target))
    first = _put(client, pid).json()["tax_id"]
    second = _put(client, pid, {"themes": [{"name": "Solo", "keywords": ["prezzo"]}]}).json()["tax_id"]
    for job in jobs:
        job()
    db.expire_all()
    assert db.get(ProjectThemes, first).assignments_data_ver is None
    assert db.get(ProjectThemes, second).assignments_data_ver == len(TEXTS)
    assert not themes_api._REBUILDING
    from app.models import MentionTheme
    pairs = db.query(MentionTheme).filter_by(project_id=pid).all()
    assert {p.tax_ref for p in pairs} == {second}
    assert len(pairs) == len({(p.mention_id, p.theme_id) for p in pairs}) == 2


def test_rebuild_job_failure_clears_flag(client, db_engine, db_org_id, monkeypatch):
    pid, _ = _seed(db_engine, db_org_id)

    def _boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(themes_api, "rebuild_assignments", _boom)
    r = _put(client, pid)
    assert r.status_code == 200
    assert not themes_api._REBUILDING
    st = client.get(f"/projects/{pid}/themes/status").json()
    assert st["rebuilding"] is False


def _member_session(db_engine, org_id=None):
    from app.security.passwords import hash_password
    from app.security.tokens import new_token
    S = sessionmaker(bind=db_engine)
    with S() as s:
        if org_id is None:
            o = Organization(name="Members"); s.add(o); s.flush(); org_id = o.id
        u = User(org_id=org_id, email="member@t.io", password_hash=hash_password("x"),
                 name="M", role="member", email_verified=True)
        s.add(u); s.flush()
        plain, h = new_token()
        s.add(DbSession(user_id=u.id, token_hash=h, expires_at=datetime.now(timezone.utc) + timedelta(days=7)))
        s.commit()
        return org_id, plain


def test_manual_save_member_allowed(raw_client, db_engine):
    org_id, cookie = _member_session(db_engine)
    pid, _ = _seed(db_engine, org_id)
    raw_client.cookies.set("ri_session", cookie)
    r = _put(raw_client, pid)
    assert r.status_code == 200, r.text
    assert raw_client.get(f"/projects/{pid}/themes/status").json()["source"] == "manual"


def test_manual_save_cross_org_404(raw_client, db_engine, db):
    _, cookie = _member_session(db_engine)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        o = Organization(name="Other"); s.add(o); s.commit(); other = o.id
    pid, _ = _seed(db_engine, other)
    raw_client.cookies.set("ri_session", cookie)
    assert _put(raw_client, pid).status_code == 404
    assert raw_client.get(f"/projects/{pid}/themes/status").status_code == 404
    assert db.query(ProjectThemes).filter_by(project_id=pid).count() == 1


# --- Fix round 1 ------------------------------------------------------------------------------
import threading  # noqa: E402

from app.metrics import theme_store  # noqa: E402


def test_two_saves_real_threads_rebuild_serialised(client, db_engine, db_org_id, db, monkeypatch):
    """I1: due salvataggi ravvicinati con thread VERI: i job non ricostruiscono mai insieme,
    l'ultimo vince, nessuna violazione di unicità, flag ripulito."""
    pid, _ = _seed(db_engine, db_org_id)
    real = theme_store.rebuild_assignments
    entered, release = threading.Event(), threading.Event()
    state = {"active": 0, "max": 0, "calls": [], "errors": []}
    guard = threading.Lock()

    def slow_rebuild(s, project_id, taxonomy, row):
        with guard:
            state["active"] += 1
            state["max"] = max(state["max"], state["active"])
            state["calls"].append(row.id)
            first = len(state["calls"]) == 1
        try:
            if first:
                entered.set()
                assert release.wait(10)
            return real(s, project_id, taxonomy, row)
        except Exception as e:  # pragma: no cover - registrato per l'assert
            state["errors"].append(repr(e))
            raise
        finally:
            with guard:
                state["active"] -= 1

    threads: list[threading.Thread] = []

    def spawn(target):
        t = threading.Thread(target=target, daemon=True)
        threads.append(t)
        t.start()

    monkeypatch.setattr(themes_api, "rebuild_assignments", slow_rebuild)
    monkeypatch.setattr(themes_api, "_spawn", spawn)
    first = _put(client, pid).json()["tax_id"]
    assert entered.wait(10)
    second = _put(client, pid, {"themes": [{"name": "Solo", "keywords": ["prezzo"]}]}).json()["tax_id"]
    release.set()
    for t in threads:
        t.join(20)
    assert not any(t.is_alive() for t in threads)
    assert state["errors"] == [] and state["max"] == 1
    assert state["calls"][-1] == second and state["calls"].count(second) == 1
    db.expire_all()
    assert db.get(ProjectThemes, second).assignments_data_ver == len(TEXTS)
    from app.models import MentionTheme
    assert {p.tax_ref for p in db.query(MentionTheme).filter_by(project_id=pid)} == {second}
    assert not themes_api._REBUILDING
    assert first != second


def _no_rebuild(monkeypatch):
    """Durante il ricalcolo i lettori NON devono entrare in rebuild_assignments (attesa sul lock)."""
    def _boom(*a, **k):
        raise AssertionError("un lettore ha atteso/avviato il ricalcolo")
    monkeypatch.setattr(theme_store, "rebuild_assignments", _boom)


def test_readers_do_not_wait_during_rebuild_and_never_cache_degraded(client, db_engine, db_org_id, monkeypatch):
    pid, _ = _seed(db_engine, db_org_id)
    jobs = []
    monkeypatch.setattr(themes_api, "_spawn", lambda target: jobs.append(target))
    assert _put(client, pid).json()["rebuilding"] is True
    with monkeypatch.context() as m:
        _no_rebuild(m)
        th = client.get(f"/projects/{pid}/themes").json()
        assert th["rebuilding"] is True and th["needs_generation"] is False
        assert [t["name"] for t in th["themes"]] == ["Consegne e corrieri", "Assistenza", "Tecnico"]
        assert th["meta"]["source"] == "manual"
        lens = client.get(f"/projects/{pid}/lens/rows").json()
        assert lens["themes_rebuilding"] is True and all(r["t"] == [] for r in lens["rows"])
        assert set(lens["themes"]) == {"Consegne e corrieri", "Assistenza", "Tecnico"}
        net = client.get(f"/projects/{pid}/analytics/theme-network").json()
        assert net["rebuilding"] is True and net["nodes"] == []
        mom = client.get(f"/projects/{pid}/analytics/momentum").json()
        assert mom["rebuilding"] is True and mom["movers"] == {"rising": [], "falling": []}
        ex = client.get(f"/projects/{pid}/themes/examples").json()
        assert ex["rebuilding"] is True and all(v == [] for v in ex["examples"].values())
        # pannelli con righe limitate (picchi): oracolo live, nessuna attesa, risultato esatto
        assert client.get(f"/projects/{pid}/analytics/summary").status_code == 200
        assert client.get(f"/projects/{pid}/analytics/interaction-peak",
                          params={"week_start": "2026-04-27"}).status_code == 200
    for job in jobs:
        job()
    assert not themes_api._REBUILDING
    th2 = client.get(f"/projects/{pid}/themes").json()
    assert "rebuilding" not in th2 and th2["total"] > 0
    lens2 = client.get(f"/projects/{pid}/lens/rows").json()
    assert "themes_rebuilding" not in lens2 and any(r["t"] for r in lens2["rows"])
    net2 = client.get(f"/projects/{pid}/analytics/theme-network").json()
    assert "rebuilding" not in net2 and net2["nodes"]
    mom2 = client.get(f"/projects/{pid}/analytics/momentum").json()
    assert "rebuilding" not in mom2
    ex2 = client.get(f"/projects/{pid}/themes/examples").json()
    assert "rebuilding" not in ex2 and any(ex2["examples"].values())
    # le risposte dopo il ricalcolo sono quelle calcolate da zero (nessuna voce degradata in cache)
    full = {u: client.get(u).content for u in (f"/projects/{pid}/themes", f"/projects/{pid}/lens/rows",
                                                f"/projects/{pid}/analytics/theme-network",
                                                f"/projects/{pid}/analytics/momentum",
                                                f"/projects/{pid}/themes/examples")}
    graph_cache.clear(); graph_cache.panels.clear()
    for u, body in full.items():
        assert client.get(u).content == body, u


def test_peak_panels_identical_during_rebuild(client, db_engine, db_org_id, monkeypatch):
    """Picchi/estremi durante il ricalcolo usano l'oracolo live sulle righe limitate:
    stesso risultato che a store valido."""
    pid, _ = _seed(db_engine, db_org_id)
    urls = [f"/projects/{pid}/analytics/summary",
            f"/projects/{pid}/analytics/interaction-peak?week_start=2026-04-27",
            f"/projects/{pid}/analytics/sentiment-peak?week_start=2026-04-27&polarity=negative"]
    jobs = []
    monkeypatch.setattr(themes_api, "_spawn", lambda target: jobs.append(target))
    _put(client, pid)
    with monkeypatch.context() as m:
        _no_rebuild(m)
        during = [client.get(u).content for u in urls]
    for job in jobs:
        job()
    graph_cache.panels.clear()
    after = [client.get(u).content for u in urls]
    assert during == after


# --- Task 3 fix round 1 -----------------------------------------------------------------------

def test_audit_failure_does_not_leave_flag_stuck(client, db_engine, db_org_id, db, monkeypatch):
    """I-B: un registro di sicurezza che fallisce non lascia il flag di ricalcolo appeso."""
    from app.security import audit as audit_mod
    pid, _ = _seed(db_engine, db_org_id)

    def _boom(*a, **k):
        raise RuntimeError("audit giù")
    monkeypatch.setattr(audit_mod, "record", _boom)
    r = _put(client, pid)
    assert r.status_code == 200, r.text
    assert theme_store._REBUILDING == set()
    st = client.get(f"/projects/{pid}/themes/status").json()
    assert st["rebuilding"] is False and st["store_valid"] is True


def test_audit_and_spawn_failure_clear_flag(client, db_engine, db_org_id, monkeypatch):
    from app.security import audit as audit_mod
    pid, _ = _seed(db_engine, db_org_id)
    monkeypatch.setattr(audit_mod, "record", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))

    def _no_thread(target):
        raise RuntimeError("niente thread")
    monkeypatch.setattr(themes_api, "_spawn", _no_thread)
    r = _put(client, pid)
    assert r.status_code == 200 and r.json()["rebuilding"] is False
    assert theme_store._REBUILDING == set()


def test_flag_cleared_before_warmer_enqueue(client, db_engine, db_org_id, monkeypatch):
    """Minor 1: il warmer non deve trovare la tassonomia ancora 'in ricalcolo'."""
    from app.metrics import warmer
    pid, _ = _seed(db_engine, db_org_id)
    seen = []
    monkeypatch.setattr(warmer, "enqueue", lambda p, reason: seen.append(set(theme_store._REBUILDING)))
    assert _put(client, pid).status_code == 200
    assert seen == [set()]


def test_get_themes_returns_saved_warnings_manual_and_empty_for_ai(client, db_engine, db_org_id):
    pid, _ = _seed(db_engine, db_org_id)
    assert client.get(f"/projects/{pid}/themes").json()["meta"]["warnings"] == []  # riga AI
    r = _put(client, pid, {"themes": [{"name": "Iva", "keywords": ["iva", "fattura"]}]})
    assert r.status_code == 200, r.text
    meta = client.get(f"/projects/{pid}/themes").json()["meta"]
    assert meta["source"] == "manual"
    assert {"theme_id": "iva", "keyword": "iva", "code": "short"} in meta["warnings"]
