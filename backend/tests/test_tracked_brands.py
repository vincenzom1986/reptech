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
