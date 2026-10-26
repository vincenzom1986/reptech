"""Scoperta di temi e brand senza AI (spec 2026-10-26-discovery-no-ai-design)."""
import random
from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.metrics import discovery
from app.metrics.discovery import discover_brands, discover_themes
from app.models import AiUsage, IndexConfig, Mention, Organization, Project
from tests.test_settings_role_gate import _make_user, _set_cookie

CORE = ["telefono", "smartphone", "cellulare", "modello", "acquisto", "negozio", "garanzia", "assistenza"]
SUB1 = ["batteria", "ricarica", "caricatore", "autonomia", "durata", "consumo", "energia", "alimentatore"]
SUB2 = ["fotocamera", "obiettivo", "scatto", "zoom", "immagini", "sensore", "selfie", "notturna"]
SHIP = ["spedizione", "corriere", "pacco", "consegna", "ritardo", "tracking", "magazzino", "imballo"]
PRICE = ["prezzo", "costo", "offerta", "sconto", "risparmio", "listino", "rata", "promozione"]
NOISE = ["ciao", "grazie", "davvero", "comunque", "gennaio", "bello", "meglio", "scritto"]


def _corpus(seed=7, n=400):
    """200 testi «telefono» (metà batteria, metà fotocamera) + 100 spedizioni + 100 prezzi,
    ognuno con 2 parole di conversazione generica."""
    rng = random.Random(seed)
    docs = []
    for i in range(n):
        if i < n // 2:
            w = rng.sample(CORE, 2) + rng.sample(SUB1 if i % 2 else SUB2, 2)
        elif i < 3 * n // 4:
            w = rng.sample(SHIP, 3)
        else:
            w = rng.sample(PRICE, 3)
        w += rng.sample(NOISE, 2)
        rng.shuffle(w)
        docs.append(" ".join(w))
    return docs


def _kw_set(theme):
    return set(theme["keywords"])


# --- temi: funzioni pure ------------------------------------------------------------------

def test_themes_found_with_coverage():
    r = discover_themes(_corpus())
    assert r["sample"] == 400
    groups = [_kw_set(t) for t in r["themes"]]
    assert any(g <= set(SHIP) and len(g) >= 5 for g in groups)
    assert any(g <= set(PRICE) and len(g) >= 5 for g in groups)
    by_cov = {t["name"]: t["coverage"] for t in r["themes"]}
    assert sorted(by_cov.values(), reverse=True) == [t["coverage"] for t in r["themes"]]
    assert r["coverage_total"] == 400


def test_generic_words_and_months_never_proposed():
    r = discover_themes(_corpus())
    all_kw = {k for t in r["themes"] for k in t["keywords"]}
    all_kw |= {k for t in r["themes"] for s in t["subthemes"] for k in s["keywords"]}
    assert not all_kw & set(NOISE)


def test_only_generic_conversation_gives_no_theme():
    rng = random.Random(1)
    words = ["ciao", "grazie", "davvero", "comunque", "meglio", "scritto", "link", "caso", "bello",
             "sempre", "giorno", "proprio"]
    docs = [" ".join(rng.sample(words, 4)) for _ in range(300)]
    assert discover_themes(docs)["themes"] == []


def test_big_theme_split_into_subthemes():
    r = discover_themes(_corpus())
    big = max(r["themes"], key=lambda t: t["coverage"])
    assert big["coverage"] > 0.35 * 400
    subs = [set(s["keywords"]) for s in big["subthemes"]]
    assert any(s <= set(SUB1) and len(s) >= 5 for s in subs)
    assert any(s <= set(SUB2) and len(s) >= 5 for s in subs)
    small = [t for t in r["themes"] if t["coverage"] <= 0.35 * 400]
    assert small and all(t["subthemes"] == [] for t in small)
    assert all("subthemes" not in s for s in big["subthemes"])   # profondità 1


def test_themes_deterministic():
    docs = _corpus()
    assert discover_themes(docs) == discover_themes(list(docs))


def test_brand_terms_excluded_from_themes():
    r = discover_themes(_corpus(), brand_terms=["Spedizione", "corriere express"])
    all_kw = {k for t in r["themes"] for k in t["keywords"]}
    assert "spedizione" not in all_kw and "corriere" not in all_kw and "express" not in all_kw


def test_hashtags_added_to_their_theme():
    docs = _corpus()
    docs = [d + (" #spedizionelampo" if any(w in d.split() for w in SHIP) else "") for d in docs]
    r = discover_themes(docs)
    ship = next(t for t in r["themes"] if _kw_set(t) & set(SHIP))
    assert "#spedizionelampo" in ship["keywords"]
    others = [t for t in r["themes"] if t is not ship]
    assert all("#spedizionelampo" not in t["keywords"] for t in others)


def test_viral_hashtags_ignored():
    docs = [d + " #foryou #fyp" for d in _corpus()]
    all_kw = {k for t in discover_themes(docs)["themes"] for k in t["keywords"]}
    assert "#foryou" not in all_kw and "#fyp" not in all_kw


def test_min_df_scales_and_small_input_is_empty():
    assert discover_themes([])["themes"] == []
    assert discover_themes(["batteria scarica", "batteria nuova"])["themes"] == []
    # parole sotto la soglia scalata non entrano: 3 documenti su 400 con una parola rara
    docs = _corpus() + ["zanzara puntura prurito"] * 2
    all_kw = {k for t in discover_themes(docs)["themes"] for k in t["keywords"]}
    assert "zanzara" not in all_kw


def test_keywords_are_findable_words_only():
    docs = [d + " https://esempio.it/spedizione123 @corriere_bot abc123 batteria2" for d in _corpus()]
    for t in discover_themes(docs)["themes"]:
        for k in t["keywords"]:
            assert k[0] in "#@" or k.isalpha(), k
            assert "123" not in k and "esempio" not in k


def test_theme_names_unique():
    names = [t["name"].casefold() for t in discover_themes(_corpus())["themes"]]
    assert len(names) == len(set(names))


# --- brand: funzioni pure -----------------------------------------------------------------

CHANNELS = ["Instagram", "Facebook", "TikTok", "Twitter", "News"]


def _brand_rows():
    rng = random.Random(3)
    rows = []
    for i in range(120):
        ch = CHANNELS[i % len(CHANNELS)]
        brand = ["Veralab", "VeraLab", "veralab"][i % 3]
        rows.append((f"oggi ho provato il rossetto di {brand} a Milano, a Gennaio", ch))
        if i % 2 == 0:
            rows.append((f"il siero di Skinlab mi piace, comprato da Douglas", ch))
        if i < 15:
            rows.append(("adoro Solocanale davvero", "Instagram"))   # un solo canale
        rows.append((rng.choice(["Oggi piove", "Domani vado", "Grazie mille"]) + " a tutti", ch))
    return rows


def _names(res):
    return [b["name"] for b in res["brands"]]


def test_brands_found_and_case_variants_merged():
    res = discover_brands(_brand_rows())
    names = _names(res)
    assert sum(n.lower() == "veralab" for n in names) == 1
    vb = next(b for b in res["brands"] if b["name"].lower() == "veralab")
    assert vb["name"] == "VeraLab"           # pari merito: vince la variante con maiuscole interne
    assert vb["mentions"] == 120 and vb["channels"] == 5
    assert vb["keywords"] == ["VeraLab"]
    assert "Skinlab" in names and "Douglas" in names
    assert names[0] == "VeraLab"             # ordinati per mention


def test_brands_exclude_cities_months_and_sentence_start():
    names = {n.lower() for n in _names(discover_brands(_brand_rows()))}
    assert not names & {"milano", "gennaio", "oggi", "domani", "grazie"}


def test_brands_need_channels_and_mentions():
    names = _names(discover_brands(_brand_rows()))
    assert "Solocanale" not in names          # 15 mention ma un solo canale su 5
    few = [("compro sempre da Rarissimo", c) for c in CHANNELS] * 1
    assert discover_brands(few)["brands"] == []   # 5 mention < 10


def test_brands_few_channels_threshold_relaxed():
    rows = [(f"il nuovo profumo di Aurelia {i}", ["Instagram", "Facebook"][i % 2]) for i in range(12)]
    assert "Aurelia" in _names(discover_brands(rows))


def test_brands_existing_excluded():
    names = _names(discover_brands(_brand_rows(), existing=["veralab"]))
    assert all(n.lower() != "veralab" for n in names)


def test_brands_mostly_lowercase_words_dropped():
    rows = [(f"una buona Crema per il viso {i}", CHANNELS[i % 5]) for i in range(12)]
    rows += [(f"la crema idratante e la crema solare {i}", CHANNELS[i % 5]) for i in range(30)]
    assert "Crema" not in _names(discover_brands(rows))


def test_brands_zero_match_discarded(monkeypatch):
    real = discovery._match_counts

    def fake(texts, brands):
        out = real(texts, brands)
        out["Skinlab"] = 0
        return out

    monkeypatch.setattr(discovery, "_match_counts", fake)
    names = _names(discover_brands(_brand_rows()))
    assert "Skinlab" not in names and "VeraLab" in names


def test_brands_longer_sequence_wins_when_it_covers_the_part():
    rows = [(f"intervista a Cristina Fogazzi oggi {i}", CHANNELS[i % 5]) for i in range(20)]
    names = _names(discover_brands(rows))
    assert "Cristina Fogazzi" in names
    assert "Cristina" not in names and "Fogazzi" not in names


def test_brands_deterministic():
    rows = _brand_rows()
    assert discover_brands(rows) == discover_brands(list(reversed(rows)))


# --- endpoint -----------------------------------------------------------------------------

def _seed(db_engine, org_id, texts, channels=None, spam_every=0):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="D", org_id=org_id)
        s.add(p)
        s.flush()
        for i, t in enumerate(texts):
            ch = channels[i % len(channels)] if channels else "twitter"
            s.add(Mention(project_id=p.id, text=t, channel=ch,
                          spam=bool(spam_every and i % spam_every == 0),
                          published_at=datetime(2026, 1, 1, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def _other_org_project(db_engine, texts):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name="Altra")
        s.add(org)
        s.commit()
        oid = org.id
    return _seed(db_engine, oid, texts)


def test_themes_discover_endpoint(client, db_engine, db_org_id, db):
    pid = _seed(db_engine, db_org_id, _corpus())
    r = client.post(f"/projects/{pid}/themes/discover")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["method"] == "statistical"
    assert body["sample"] == 400 and body["exact"] is True
    assert body["themes"] and body["coverage_total"] == 400
    t0 = body["themes"][0]
    assert set(t0) == {"name", "keywords", "coverage", "subthemes"}
    assert db.query(AiUsage).count() == 0


def test_themes_discover_matches_pure_and_is_cached(client, db_engine, db_org_id, monkeypatch):
    docs = _corpus()
    pid = _seed(db_engine, db_org_id, docs)
    a = client.post(f"/projects/{pid}/themes/discover").json()
    assert a["themes"] == discover_themes(docs)["themes"]
    calls = []
    monkeypatch.setattr(discovery, "discover_themes", lambda *a, **k: calls.append(1))
    b = client.post(f"/projects/{pid}/themes/discover").json()
    assert a == b and calls == []


def test_themes_discover_respects_spam_filter(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, _corpus(), spam_every=4)
    assert client.post(f"/projects/{pid}/themes/discover").json()["sample"] == 300
    r = client.post(f"/projects/{pid}/themes/discover?exclude_spam=false").json()
    assert r["sample"] == 400


def test_themes_discover_strided_sample(client, db_engine, db_org_id, monkeypatch):
    import app.api.themes as themes_api
    monkeypatch.setattr(themes_api, "DISCOVERY_SAMPLE_CAP", 100)
    pid = _seed(db_engine, db_org_id, _corpus())
    body = client.post(f"/projects/{pid}/themes/discover").json()
    assert body["sample"] == 100 and body["exact"] is False


def test_themes_discover_tracked_brands_excluded(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, _corpus())
    S = sessionmaker(bind=db_engine)
    with S() as s:
        s.add(IndexConfig(project_id=pid, config={"tracked_brands": [
            {"name": "Corriere", "keywords": ["corriere", "spedizione"]}]}))
        s.commit()
    body = client.post(f"/projects/{pid}/themes/discover").json()
    kws = {k for t in body["themes"] for k in t["keywords"]}
    assert "corriere" not in kws and "spedizione" not in kws


def test_themes_discover_empty_project(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, [])
    body = client.post(f"/projects/{pid}/themes/discover").json()
    assert body["themes"] == [] and body["sample"] == 0


def test_themes_discover_other_org_404(client, db_engine):
    pid = _other_org_project(db_engine, _corpus())
    assert client.post(f"/projects/{pid}/themes/discover").status_code == 404


def test_themes_discover_works_with_ai_off(client, ai_off, db_engine, db_org_id, db):
    pid = _seed(db_engine, db_org_id, _corpus())
    r = client.post(f"/projects/{pid}/themes/discover")
    assert r.status_code == 200 and r.json()["themes"]
    assert db.query(AiUsage).count() == 0


def test_themes_discover_member_allowed(raw_client, db_engine):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name="TemiOrg")
        s.add(org)
        s.flush()
        member = _make_user(s, org.id, "m@t.io", "member")
        s.commit()
        oid = org.id
    pid = _seed(db_engine, oid, _corpus())
    _set_cookie(raw_client, member)
    assert raw_client.post(f"/projects/{pid}/themes/discover").status_code == 200


def test_brands_discover_endpoint(client, db_engine, db_org_id, db):
    rows = _brand_rows()
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="B", org_id=db_org_id)
        s.add(p)
        s.flush()
        for t, ch in rows:
            s.add(Mention(project_id=p.id, text=t, channel=ch,
                          published_at=datetime(2026, 1, 1, tzinfo=timezone.utc)))
        s.add(IndexConfig(project_id=p.id, config={"tracked_brands": [
            {"name": "Douglas", "keywords": ["douglas"]}]}))
        s.commit()
        pid = p.id
    r = client.post(f"/projects/{pid}/brands/discover")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["method"] == "statistical" and body["sample"] == len(rows)
    names = [b["name"] for b in body["brands"]]
    assert names[0] == "VeraLab" and "Skinlab" in names
    assert "Douglas" not in names                       # già tracciato
    assert set(body["brands"][0]) == {"name", "keywords", "mentions", "channels"}
    assert db.query(AiUsage).count() == 0
    again = client.post(f"/projects/{pid}/brands/discover").json()
    assert again == body


def test_brands_discover_works_with_ai_off(client, ai_off, db_engine, db_org_id, db):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="B", org_id=db_org_id)
        s.add(p)
        s.flush()
        for t, ch in _brand_rows():
            s.add(Mention(project_id=p.id, text=t, channel=ch))
        s.commit()
        pid = p.id
    r = client.post(f"/projects/{pid}/brands/discover")
    assert r.status_code == 200 and r.json()["brands"]
    assert db.query(AiUsage).count() == 0


def test_brands_discover_member_forbidden(raw_client, db_engine):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name="BrandDisc")
        s.add(org)
        s.flush()
        member = _make_user(s, org.id, "m@bd.io", "member")
        s.commit()
        oid = org.id
    pid = _seed(db_engine, oid, [t for t, _ in _brand_rows()])
    _set_cookie(raw_client, member)
    assert raw_client.post(f"/projects/{pid}/brands/discover").status_code == 403


def test_brands_discover_other_org_404(client, db_engine):
    pid = _other_org_project(db_engine, [t for t, _ in _brand_rows()])
    assert client.post(f"/projects/{pid}/brands/discover").status_code == 404


# --- revisione: correttezza, parità, ordine -----------------------------------------------

def test_fast_match_counts_identical_to_brand_store():
    from app.metrics.brand_store import match_counts
    from app.metrics.discovery import _match_counts
    texts = [
        "Veralab è top", "VERALAB!", "#veralab", "@veralab ciao", "superveralab", "veralab_x",
        "İstanbul e Istanbul", "ıstanbul", "ſuper Super", "Kelvin Kelvin kelvin",
        "ΣΟΦΟΣ σοφος σοφοσ", "dell'Veralab", "Pixi Lip Tone e pixi", "pixi-lip", "", "  ",
        "Città Bella città", "naïve Naïve", "straße STRASSE", "Ünïcödé ünïcödé",
    ] * 3
    brands = [{"name": n, "keywords": [n]} for n in
              ["Veralab", "Istanbul", "Super", "Kelvin", "Σοφος", "Pixi", "Pixi Lip Tone",
               "Città", "Naïve", "Straße", "Ünïcödé", "Lip"]]
    brands.append({"name": "Multi", "keywords": ["kelvin", "pixi"]})
    assert _match_counts(texts, brands) == match_counts(texts, brands)
    rng = random.Random(5)
    alphabet = "abcdeiksIKS İıſΣσςK@#'-_ àè"
    rnd = ["".join(rng.choice(alphabet) for _ in range(rng.randint(0, 40))) for _ in range(400)]
    kws = [{"name": w, "keywords": [w]} for w in ["ik", "Kis", "sea", "AB", "ìè"]]
    assert _match_counts(rnd, kws) == match_counts(rnd, kws)


def test_brands_without_channel():
    rows = [(f"il nuovo profumo di Aurelia {i}", None) for i in range(30)]
    assert "Aurelia" in _names(discover_brands(rows))


def test_theme_coverage_matches_shown_keywords():
    # un tema con 16 parole: se ne propongono 10, la copertura deve contare solo quelle
    rng = random.Random(9)
    big = SHIP + PRICE
    docs = [" ".join(rng.sample(big, 3) + rng.sample(NOISE, 2)) for _ in range(300)]
    docs += [" ".join(rng.sample(SUB1, 3)) for _ in range(100)]
    r = discover_themes(docs)
    assert any(len(t["keywords"]) == 10 for t in r["themes"])
    covered = set()
    for t in r["themes"]:
        words = {k for k in t["keywords"] if k[0] not in "#@"}
        cov = [i for i, d in enumerate(docs) if len(set(d.split()) & words) >= 2]
        assert t["coverage"] == len(cov), t["name"]
        covered.update(cov)
    assert r["coverage_total"] == len(covered)


def test_subthemes_exclude_other_theme_keywords_and_names_unique():
    r = discover_themes(_corpus())
    theme_kw = {k for t in r["themes"] for k in t["keywords"]}
    names = [t["name"].casefold() for t in r["themes"]]
    for t in r["themes"]:
        for s in t["subthemes"]:
            assert not set(s["keywords"]) & theme_kw
            names.append(s["name"].casefold())
    assert len(names) == len(set(names))


def test_hashtag_not_duplicated_with_its_word():
    docs = _corpus()
    docs = [d + (" #spedizione" if i % 2 and any(w in d.split() for w in SHIP) else "")
            for i, d in enumerate(docs)]
    themes = discover_themes(docs)["themes"]
    assert any("spedizione" in t["keywords"] for t in themes)   # il caso si presenta davvero
    for t in themes:
        for k in t["keywords"]:
            if k.startswith("#"):
                assert k[1:] not in t["keywords"], (k, t["keywords"])


def test_brand_tag_without_spaces_excluded_from_themes():
    docs = [d + (" #corriereexpress" if any(w in d.split() for w in SHIP) else "") for d in _corpus()]
    r = discover_themes(docs, brand_terms=["Corriere Express"])
    assert all("#corriereexpress" not in t["keywords"] for t in r["themes"])


def test_existing_brand_overlap_excluded():
    names = _names(discover_brands(_brand_rows(), existing=["veralab cosmetics"]))
    assert all(n.lower() != "veralab" for n in names)


def test_pure_functions_stable_under_input_order():
    docs = _corpus()
    shuffled = list(docs)
    random.Random(11).shuffle(shuffled)
    assert discover_themes(docs) == discover_themes(shuffled)
    rows = _brand_rows()
    rs = list(rows)
    random.Random(11).shuffle(rs)
    assert discover_brands(rows) == discover_brands(rs)


def test_blank_texts_do_not_waste_the_sample(client, db_engine, db_org_id, monkeypatch):
    import app.api.themes as themes_api
    monkeypatch.setattr(themes_api, "DISCOVERY_SAMPLE_CAP", 100)
    pid = _seed(db_engine, db_org_id, _corpus() + ["   "] * 200 + [""] * 50)
    assert client.post(f"/projects/{pid}/themes/discover").json()["sample"] == 100


def test_brands_discover_respects_spam_filter(client, db_engine, db_org_id):
    rows = _brand_rows()
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="B", org_id=db_org_id)
        s.add(p)
        s.flush()
        for i, (t, ch) in enumerate(rows):
            s.add(Mention(project_id=p.id, text=t, channel=ch, spam="Skinlab" in t))
        s.commit()
        pid = p.id
    names = [b["name"] for b in client.post(f"/projects/{pid}/brands/discover").json()["brands"]]
    assert "Skinlab" not in names and "VeraLab" in names
    with_spam = client.post(f"/projects/{pid}/brands/discover?exclude_spam=false").json()
    assert "Skinlab" in [b["name"] for b in with_spam["brands"]]
    assert with_spam["sample"] > client.post(f"/projects/{pid}/brands/discover").json()["sample"]
