from app.metrics.brands import _as_entries, brand_comparison


def _row(text, sent=0.5):
    return {"text": text, "sentiment": sent, "reach": 0}


# ---------------------------------------------------------------------------
# _as_entries
# ---------------------------------------------------------------------------

def test_as_entries_normalizes_strings_and_dicts():
    entries = _as_entries(["Eni", {"name": "ADM", "keywords": ["adm", "agenzia dogane"]}])
    assert entries[0] == {"id": "brand0", "name": "Eni", "keywords": ["Eni"]}
    assert entries[1] == {"id": "brand1", "name": "ADM", "keywords": ["adm", "agenzia dogane"]}


# ---------------------------------------------------------------------------
# brand_comparison con keywords (e retro-compat nomi-soli)
# ---------------------------------------------------------------------------

def test_brand_comparison_matches_on_keywords_not_only_name():
    rows = [
        _row("l'agenzia dogane ha pubblicato il bando"),   # matcha ADM via alias
        _row("post su ADM e controlli", -0.9),              # matcha ADM via acronimo
        _row("admin di sistema"),                            # NON matcha (parola intera)
        _row("nulla a che vedere"),
        _row("Eni presenta i risultati"),                    # matcha Eni
    ]
    out = brand_comparison(rows, [
        {"name": "ADM", "keywords": ["adm", "agenzia dogane"]},
        {"name": "Eni", "keywords": ["eni"]},
    ])
    by_name = {b["brand"]: b for b in out}
    assert by_name["ADM"]["volume"] == 2
    assert by_name["Eni"]["volume"] == 1
    # SoV normalizzata sui volumi dei brand: 2/3 e 1/3
    assert by_name["ADM"]["share_of_voice"] > by_name["Eni"]["share_of_voice"]


def test_brand_comparison_string_input_backwards_compatible():
    rows = [_row("Eni annuncia"), _row("plenitude cresce")]
    out = brand_comparison(rows, ["Eni", "Plenitude"])
    by_name = {b["brand"]: b for b in out}
    assert by_name["Eni"]["volume"] == 1
    assert by_name["Plenitude"]["volume"] == 1


# ---------------------------------------------------------------------------
# validazione tracked_brands in _validate_config (via endpoint index-config)
# ---------------------------------------------------------------------------

def _mk_project(client, name="BrandCfg"):
    return client.post("/projects", json={"name": name}).json()["id"]


def test_config_tracked_brands_accept_and_reject(client):
    pid = _mk_project(client)
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    ok = {**cfg, "tracked_brands": [{"name": "ADM", "keywords": ["adm", "agenzia dogane"]}]}
    assert client.put(f"/projects/{pid}/index-config", json={"config": ok}).status_code == 200
    # nome vuoto
    bad = {**cfg, "tracked_brands": [{"name": " ", "keywords": ["x"]}]}
    assert client.put(f"/projects/{pid}/index-config", json={"config": bad}).status_code == 422
    # keywords vuote
    bad = {**cfg, "tracked_brands": [{"name": "X", "keywords": []}]}
    assert client.put(f"/projects/{pid}/index-config", json={"config": bad}).status_code == 422
    # duplicato case-insensitive
    bad = {**cfg, "tracked_brands": [{"name": "ADM", "keywords": ["a"]}, {"name": "adm", "keywords": ["b"]}]}
    assert client.put(f"/projects/{pid}/index-config", json={"config": bad}).status_code == 422
    # cap 10
    bad = {**cfg, "tracked_brands": [{"name": f"B{i}", "keywords": ["k"]} for i in range(11)]}
    assert client.put(f"/projects/{pid}/index-config", json={"config": bad}).status_code == 422
    # assente -> ok (retro-compat)
    no_tb = {k: v for k, v in cfg.items() if k != "tracked_brands"}
    assert client.put(f"/projects/{pid}/index-config", json={"config": no_tb}).status_code == 200


# ---------------------------------------------------------------------------
# Task 2: filtro brand end-to-end sugli endpoint + endpoint confronto
# ---------------------------------------------------------------------------

from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Organization, Project


def _seed_brand_project(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="BrandProj", org_id=org_id)
        s.add(p)
        s.flush()
        for i, (text, sent) in enumerate([
            ("l'agenzia dogane pubblica il bando", 0.9),
            ("controlli ADM in porto", -0.9),
            ("admin di sistema aggiornato", 0.1),      # NON matcha (parola intera)
            ("giornata di sole", 0.5),
        ]):
            s.add(Mention(project_id=p.id, text=text, author_handle=f"@u{i}",
                          url=f"http://x/{i}", sentiment=sent, channel="tw",
                          published_at=datetime(2026, 1, 10 + i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def _set_brands(client, pid, brands):
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    r = client.put(f"/projects/{pid}/index-config", json={"config": {**cfg, "tracked_brands": brands}})
    assert r.status_code == 200


ADM = {"name": "ADM", "keywords": ["adm", "agenzia dogane"]}


def test_summary_with_brand_filters_all_panels(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [ADM])
    r = client.get(f"/projects/{pid}/analytics/summary?brand=ADM")
    assert r.status_code == 200
    body = r.json()
    assert body["total_mentions"] == 2            # solo le 2 righe che citano ADM
    assert body["sentiment_breakdown"]["positive"] == 1
    assert body["sentiment_breakdown"]["negative"] == 1


def test_summary_unknown_brand_422(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [ADM])
    assert client.get(f"/projects/{pid}/analytics/summary?brand=Ignoto").status_code == 422


def test_summary_brand_matching_everything_equals_no_brand(client, db_engine, db_org_id):
    # Parita': un brand che matcha TUTTE le righe deve produrre lo stesso summary
    # del percorso senza brand (id-list totale == nessun filtro).
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [{"name": "Tutto", "keywords": ["dogane", "adm", "admin", "sole"]}])
    with_brand = client.get(f"/projects/{pid}/analytics/summary?brand=Tutto").json()
    without = client.get(f"/projects/{pid}/analytics/summary").json()
    assert with_brand == without


def test_brand_with_no_matches_returns_empty_not_error(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [{"name": "Ghost", "keywords": ["inesistente"]}])
    r = client.get(f"/projects/{pid}/analytics/summary?brand=Ghost")
    assert r.status_code == 200
    assert r.json()["total_mentions"] == 0


def test_entities_and_wordcloud_respect_brand(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [ADM])
    wc = client.get(f"/projects/{pid}/analytics/wordcloud?brand=ADM").json()["terms"]
    assert all("sole" not in t["term"] for t in wc)   # la riga non-ADM e' esclusa
    r = client.get(f"/projects/{pid}/analytics/entities?brand=ADM")
    assert r.status_code == 200


def test_brand_comparison_endpoint(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [ADM, {"name": "Meteo", "keywords": ["sole"]}])
    r = client.get(f"/projects/{pid}/analytics/brand-comparison")
    assert r.status_code == 200
    by_name = {b["brand"]: b for b in r.json()["brands"]}
    assert by_name["ADM"]["volume"] == 2
    assert by_name["Meteo"]["volume"] == 1


def test_brand_comparison_endpoint_no_brands_422(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    assert client.get(f"/projects/{pid}/analytics/brand-comparison").status_code == 422


def test_brand_comparison_cross_org_404(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        other = Organization(name="AltraOrg")
        s.add(other)
        s.flush()
        p = Project(name="Altrui", org_id=other.id)
        s.add(p)
        s.flush()
        opid = p.id
        s.commit()
    assert client.get(f"/projects/{opid}/analytics/brand-comparison").status_code == 404


# ---------------------------------------------------------------------------
# Fix round (coverage): pin del forward di `ids` alla finestra precedente in
# sql_indices, threading brand su momentum + i 3 endpoint "picco", validazioni
# residue di tracked_brands.
# ---------------------------------------------------------------------------

def test_indices_brand_delta_uses_filtered_previous_window(client, db_engine, db_org_id):
    # Finestra corrente: righe ADM. Finestra precedente: SOLO righe non-ADM.
    # Con brand=ADM la finestra precedente FILTRATA e' vuota -> delta None per
    # visibilita' e reputazionale. Se il forward di ids alla seconda chiamata a
    # _summary_where (sql_indices.py:164) venisse perso, la prev conterrebbe le
    # righe non-ADM (count>0) -> delta verrebbe calcolato (non-None) -> il test
    # sotto fallirebbe.
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="IdxBrand", org_id=db_org_id)
        s.add(p)
        s.flush()
        # prev window (query from=01-11: durata 10g -> prev = 01-01..01-10): solo non-ADM
        for i in range(2):
            s.add(Mention(project_id=p.id, text="giornata di sole", author_handle=f"@p{i}",
                          url=f"http://x/p{i}", sentiment=0.5, channel="tw", reach=100,
                          published_at=datetime(2026, 1, 2 + i, tzinfo=timezone.utc)))
        # current window (01-11..01-20): ADM
        for i in range(2):
            s.add(Mention(project_id=p.id, text="controlli agenzia dogane", author_handle=f"@c{i}",
                          url=f"http://x/c{i}", sentiment=0.5, channel="tw", reach=100,
                          published_at=datetime(2026, 1, 12 + i, tzinfo=timezone.utc)))
        s.commit()
        pid = p.id
    _set_brands(client, pid, [ADM])
    q = "from=2026-01-11&to=2026-01-20"
    with_brand = client.get(f"/projects/{pid}/analytics/indices?{q}&brand=ADM").json()
    without = client.get(f"/projects/{pid}/analytics/indices?{q}").json()
    # senza brand: la prev window (le 2 righe "sole") non e' vuota -> delta valorizzato
    assert without["visibility"]["delta"] is not None
    assert without["reputational_impact"]["delta"] is not None
    # con brand: la prev window filtrata su ADM e' vuota -> delta None (per costruzione:
    # count(prev_conds)==0 -> il branch che calcola i delta non viene eseguito)
    assert with_brand["visibility"]["delta"] is None
    assert with_brand["reputational_impact"]["delta"] is None


def test_momentum_brand_filters_both_windows(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [ADM])
    r = client.get(f"/projects/{pid}/analytics/momentum?brand=ADM")
    assert r.status_code == 200
    kmap = {k["key"]: k for k in r.json()["kpis"]}
    assert kmap["mentions"]["current"] == 2   # solo le 2 righe ADM (senza filtro data: finestra = tutto il dataset)


def test_momentum_unknown_brand_422(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [ADM])
    assert client.get(f"/projects/{pid}/analytics/momentum?brand=Boh").status_code == 422


def test_peak_endpoints_accept_brand(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [ADM])
    # le 2 righe ADM seedate cadono il 2026-01-10 e 2026-01-11 -> settimana ISO
    # 2026-01-05..2026-01-11 (lunedi 2026-01-05)
    wk = "2026-01-05"
    r1 = client.get(f"/projects/{pid}/analytics/interaction-peak?week_start={wk}&brand=ADM")
    assert r1.status_code == 200
    r2 = client.get(f"/projects/{pid}/analytics/sentiment-peak?week_start={wk}&polarity=negative&brand=ADM")
    assert r2.status_code == 200
    # brand sconosciuto -> 422 anche sui peak (choke-point condiviso _resolve_brand_ids)
    assert client.get(f"/projects/{pid}/analytics/interaction-peak?week_start={wk}&brand=Boh").status_code == 422
    assert client.get(
        f"/projects/{pid}/analytics/sentiment-peak?week_start={wk}&polarity=negative&brand=Boh"
    ).status_code == 422


def test_peak_summary_accepts_brand(client, db_engine, db_org_id):
    # peak-summary usa un generatore LLM iniettato via DI (get_peak_summary_generator);
    # nei test lo si sovrascrive con il Fake per evitare qualunque chiamata rete
    # (stesso pattern di tests/test_peak_summary_api.py).
    from app.main import app
    from app.api.analytics import get_peak_summary_generator
    from app.ai.peak_summary import FakePeakSummaryGenerator

    app.dependency_overrides[get_peak_summary_generator] = lambda: FakePeakSummaryGenerator()
    try:
        pid = _seed_brand_project(db_engine, db_org_id)
        _set_brands(client, pid, [ADM])
        wk = "2026-01-05"
        r = client.get(f"/projects/{pid}/analytics/peak-summary?week_start={wk}&brand=ADM")
        assert r.status_code == 200
        assert client.get(
            f"/projects/{pid}/analytics/peak-summary?week_start={wk}&brand=Boh"
        ).status_code == 422
    finally:
        app.dependency_overrides.pop(get_peak_summary_generator, None)


def test_config_tracked_brands_more_rejections(client):
    pid = _mk_project(client, "BrandCfg2")
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    for bad_tb in (
        {"name": "X"},                                            # non-list
        ["ADM"],                                                   # entry non-dict
        [{"name": "X", "keywords": [123]}],                        # keyword non-str
        [{"name": "X", "keywords": ["k"] * 21}],                   # >20 keywords
    ):
        r = client.put(f"/projects/{pid}/index-config", json={"config": {**cfg, "tracked_brands": bad_tb}})
        assert r.status_code == 422, bad_tb
