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
