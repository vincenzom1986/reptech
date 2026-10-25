"""Parole suggerite + anteprima della copertura (AI opzionale F3, Task 3).

Tutto deterministico, nessuna AI: un campione LIMITATO di testi del progetto (a passo regolare
sugli id, in cache) e il vero `assign_themes` come oracolo."""
import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event
from sqlalchemy.orm import sessionmaker

from app.api import analytics as analytics_api
from app.api import themes as themes_api
from app.metrics import graph_cache, theme_manual
from app.metrics.theme_manual import coverage_preview, suggest_keywords
from app.metrics.themes import text_signature
from app.models import Mention, Organization, Project, ProjectThemes

_TEXT_COL = re.compile(r"mentions\.text\b")


def _terms(out):
    return [t["term"] for t in out]


# --- puri -----------------------------------------------------------------------------------

def test_stopwords_and_short_words_excluded():
    texts = ["la casa per tre amici con il cane"] * 5 + ["altro testo diverso qui"] * 5
    terms = _terms(suggest_keywords(texts, [], set()))
    assert "casa" in terms and "amici" in terms and "cane" in terms
    for bad in ("la", "per", "tre", "con", "il"):
        assert bad not in terms


def test_bigram_proposed():
    texts = ["mutuo a tasso fisso conveniente"] * 4 + ["offerta tasso fisso oggi"] * 3 + ["nulla"] * 10
    out = {t["term"]: t for t in suggest_keywords(texts, [], set())}
    assert "tasso fisso" in out
    assert out["tasso fisso"]["count"] == 7


def test_bigram_only_when_words_are_adjacent_with_one_space():
    texts = ["tasso, fisso"] * 5 + ["nulla qui"] * 10
    assert "tasso fisso" not in _terms(suggest_keywords(texts, [], set()))


def test_brand_excluded():
    texts = ["intesa sanpaolo mutuo casa"] * 5 + ["altro discorso lungo"] * 10
    terms = _terms(suggest_keywords(texts, [], set(), brands={"intesa"}))
    assert "intesa" not in terms and "intesa sanpaolo" not in terms
    assert "sanpaolo" in terms  # solo il termine del brand è escluso, non le altre parole


def test_generic_word_excluded():
    texts = [f"prodotto numero{chr(97 + i % 26)} buono" for i in range(18)] + ["servizio lento"] * 2
    # "prodotto" e "buono" sono nel 90% dei testi
    terms = _terms(suggest_keywords(texts, [], set()))
    assert "prodotto" not in terms and "buono" not in terms


def test_exclude_and_min_count():
    texts = ["consegna rapida"] * 5 + ["pacco rotto"] * 2 + ["altro"] * 10
    terms = _terms(suggest_keywords(texts, [], {"consegna"}))
    assert "consegna" not in terms and "rapida" in terms
    assert "pacco" not in terms  # count < 3


def test_seed_ranks_cooccurring_terms_first():
    texts = (["mutuo tasso variabile banca"] * 6 + ["mutuo rata alta"] * 4
             + ["banca chiusa sportello"] * 6 + ["consegna pacco rapida"] * 12)
    out = suggest_keywords(texts, ["Mutuo"], set())
    terms = _terms(out)
    assert "mutuo" not in terms                      # seed escluso
    assert not any("mutuo" in t.split() for t in terms)  # bigrammi col seed: ridondanti
    assert terms[0] in {"tasso", "variabile", "tasso variabile"}
    assert "consegna" not in terms                   # mai insieme a mutuo
    assert terms.index("tasso") < terms.index("banca")  # banca è ovunque: lift basso
    assert all(t["lift"] is not None for t in out)


def test_seed_without_matches_returns_empty():
    assert suggest_keywords(["consegna veloce"] * 5, ["mutuo"], set()) == []


def test_deterministic_tiebreak_term_ascending():
    texts = ["zeta alfa beta"] * 3 + ["nulla"] * 10
    out = suggest_keywords(texts, [], set())
    uni = [t["term"] for t in out if " " not in t["term"]]
    assert uni == ["alfa", "beta", "zeta"]
    assert suggest_keywords(list(reversed(texts)), [], set()) == out


def test_text_truncated_at_3000_chars_only_in_suggest():
    texts = [("riempitivo " * 300) + "parolanascosta"] * 5 + ["altro"] * 10
    assert "parolanascosta" not in _terms(suggest_keywords(texts, [], set()))


def test_no_seed_lift_is_none_and_limit():
    texts = [f"parola{chr(97 + i)} comune" for i in range(5)] * 3 + ["nulla"] * 20
    out = suggest_keywords(texts, [], set(), limit=2)
    assert len(out) == 2 and all(t["lift"] is None for t in out)


def test_coverage_preview_pure():
    tax = [{"id": "a", "name": "A", "keywords": ["consegna"]},
           {"id": "b", "name": "B", "keywords": ["prezzo", "c++"]}]
    texts = ["consegna lenta", "prezzo alto", "consegna e prezzo", "c++ rotto", "nulla", ""]
    out = coverage_preview(tax, texts)
    assert out["total"] == 6 and out["classified"] == 4
    assert out["pct"] == pytest.approx(66.7)
    assert out["themes"] == [{"id": "a", "name": "A", "count": 2, "pct": pytest.approx(33.3)},
                             {"id": "b", "name": "B", "count": 3, "pct": pytest.approx(50.0)}]


def test_coverage_preview_empty():
    out = coverage_preview([{"id": "a", "name": "A", "keywords": ["x1x"]}], [])
    assert out["total"] == 0 and out["pct"] == 0.0 and out["themes"][0]["count"] == 0


# --- API ------------------------------------------------------------------------------------

def _seed(db_engine, org_id, texts, *, spam_every=0):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Suggest", org_id=org_id); s.add(p); s.flush()
        base = datetime(2026, 5, 1, 10, tzinfo=timezone.utc)
        s.add_all([Mention(project_id=p.id, text=t, text_sig=text_signature(t), author_handle=f"@u{i}",
                           published_at=base + timedelta(hours=i), sentiment=0.0,
                           spam=bool(spam_every and i % spam_every == 0))
                   for i, t in enumerate(texts)])
        s.commit()
        return p.id


class _TextSpy:
    """Conta le righe DAVVERO lette dalle query che selezionano `mentions.text`
    (riesegue la stessa query come COUNT(*) su un cursore grezzo, senza eventi)."""

    def __init__(self, engine):
        self.engine, self.rows, self.queries = engine, 0, []
        event.listen(engine, "after_cursor_execute", self._on)

    def _on(self, conn, cursor, statement, parameters, context, executemany):
        if not statement.lstrip().upper().startswith("SELECT") or not _TEXT_COL.search(statement):
            return
        c2 = cursor.connection.cursor()
        try:
            c2.execute(f"SELECT COUNT(*) FROM ({statement}) AS _q", parameters)
            self.rows += c2.fetchone()[0]
        finally:
            c2.close()
        self.queries.append(statement)

    def close(self):
        event.remove(self.engine, "after_cursor_execute", self._on)


@pytest.fixture
def text_spy(db_engine):
    spy = _TextSpy(db_engine)
    yield spy
    spy.close()


@pytest.fixture
def no_fetch_rows(monkeypatch):
    def _boom(*a, **k):
        raise AssertionError("_fetch_rows chiamata da suggerimenti/anteprima")
    monkeypatch.setattr(analytics_api, "_fetch_rows", _boom)
    monkeypatch.setattr(themes_api, "_fetch_rows", _boom)


TAXO = {"themes": [{"name": "Mutui", "keywords": ["mutuo", "tasso fisso"]},
                   {"name": "Consegne", "keywords": ["consegna"]}]}


def _texts(n):
    pool = ["mutuo a tasso fisso conveniente", "consegna in ritardo del corriere",
            "assistenza clienti gentile", "rata del mutuo troppo alta", "pacco arrivato rotto",
            "rimborso mai arrivato", "negozio chiuso domenica"]  # 7: primo con il passo del campione
    return [f"{pool[i % len(pool)]} n{i}" for i in range(n)]


def test_suggest_reads_bounded_rows(client, db_engine, db_org_id, monkeypatch, text_spy, no_fetch_rows):
    monkeypatch.setattr(theme_manual, "_SAMPLE_CAP", 50)
    pid = _seed(db_engine, db_org_id, _texts(500))
    text_spy.rows, text_spy.queries = 0, []
    r = client.get(f"/projects/{pid}/themes/suggest-keywords")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["sample_size"] == 50 and body["exact"] is False and body["terms"]
    assert text_spy.queries, "nessuna query sul testo: la spia non sta misurando niente"
    assert text_spy.rows <= 50
    # anteprima e salvataggio (senza il ricalcolo in background) restano limitati
    graph_cache.theme_sample.clear(); graph_cache.panels.clear()
    text_spy.rows = 0
    r = client.post(f"/projects/{pid}/themes/manual/preview", json=TAXO)
    assert r.status_code == 200, r.text
    assert r.json()["sample_size"] == 50 and text_spy.rows <= 50
    graph_cache.theme_sample.clear()
    monkeypatch.setattr(themes_api, "_spawn", lambda target: None)
    text_spy.rows = 0
    assert client.put(f"/projects/{pid}/themes/manual", json=TAXO).status_code == 200
    assert text_spy.rows <= 50


def test_sample_is_regular_stride_over_ids(db_engine, db_org_id, db, monkeypatch):
    monkeypatch.setattr(theme_manual, "_SAMPLE_CAP", 10)
    pid = _seed(db_engine, db_org_id, _texts(100))
    ids = [m.id for m in db.query(Mention).filter_by(project_id=pid).order_by(Mention.id)]
    rows, exact = theme_manual.text_sample(db, pid)
    assert exact is False
    assert [r["id"] for r in rows] == [ids[(i * 100) // 10] for i in range(10)]
    assert theme_manual.text_sample(db, pid) == (rows, False)  # deterministico (e in cache)


def test_sample_excludes_spam(db_engine, db_org_id, db):
    pid = _seed(db_engine, db_org_id, _texts(20), spam_every=2)
    rows, exact = theme_manual.text_sample(db, pid)
    assert len(rows) == 10 and exact is True
    spam_ids = {m.id for m in db.query(Mention).filter_by(project_id=pid, spam=True)}
    assert not spam_ids & {r["id"] for r in rows}


def test_preview_exact_small_project(client, db_engine, db_org_id, no_fetch_rows):
    pid = _seed(db_engine, db_org_id, _texts(40), spam_every=7)
    prev = client.post(f"/projects/{pid}/themes/manual/preview", json=TAXO)
    assert prev.status_code == 200, prev.text
    p = prev.json()
    assert p["exact"] is True and p["sample_size"] == p["total"]
    assert set(p) >= {"total", "classified", "pct", "themes", "warnings", "sample_size", "exact"}
    assert [t["name"] for t in p["themes"]] == ["Mutui", "Consegne"]


def test_preview_matches_get_themes_classified(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, _texts(40) + ["c++ e e-commerce", "l'acqua è fredda", "Città rumorosa"],
                spam_every=7)
    body = {"themes": [*TAXO["themes"], {"name": "Speciali", "keywords": ["c++", "e-commerce", "l'acqua", "città"]}]}
    p = client.post(f"/projects/{pid}/themes/manual/preview", json=body).json()
    assert p["exact"] is True
    assert client.put(f"/projects/{pid}/themes/manual", json=body).status_code == 200
    g = client.get(f"/projects/{pid}/themes").json()
    assert g["classified"] == p["classified"] and g["total"] == p["total"]
    by_name = {t["name"]: t["volume"] for t in g["themes"]}
    assert {t["name"]: t["count"] for t in p["themes"]} == by_name


def test_preview_sampled_flag(client, db_engine, db_org_id, monkeypatch):
    monkeypatch.setattr(theme_manual, "_SAMPLE_CAP", 3)
    pid = _seed(db_engine, db_org_id, _texts(10))
    p = client.post(f"/projects/{pid}/themes/manual/preview", json=TAXO).json()
    assert p["exact"] is False and p["sample_size"] == 3 and p["total"] == 3


def test_preview_truncated_text_is_not_exact(client, db_engine, db_org_id, monkeypatch):
    monkeypatch.setattr(theme_manual, "_SAMPLE_TEXT_CHARS", 10)
    pid = _seed(db_engine, db_org_id, _texts(10))
    p = client.post(f"/projects/{pid}/themes/manual/preview", json=TAXO).json()
    assert p["exact"] is False and p["sample_size"] == 10


def test_preview_422_same_validation(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, _texts(5))
    r = client.post(f"/projects/{pid}/themes/manual/preview", json={"themes": [{"name": "", "keywords": ["la"]}]})
    assert r.status_code == 422
    d = r.json()["detail"]
    assert d["message"] and {e["code"] for e in d["errors"]} >= {"name_empty"}
    assert client.post(f"/projects/{pid}/themes/manual/preview", json={}).json()["detail"]["errors"][0]["code"] == "no_themes"


def test_preview_and_put_generic_and_brand_warnings(client, db_engine, db_org_id, db):
    texts = [f"prezzo del prodotto{chr(97 + i % 26)} acme" for i in range(60)]
    pid = _seed(db_engine, db_org_id, texts)
    from app.api.analytics import _get_or_seed_config
    cfg = _get_or_seed_config(db, pid)
    cfg.config = {**cfg.config, "tracked_brands": [{"name": "Acme", "keywords": ["acme"]}]}
    db.commit()
    body = {"themes": [{"name": "Prezzi", "keywords": ["prezzo", "acme"]}]}
    w = client.post(f"/projects/{pid}/themes/manual/preview", json=body).json()["warnings"]
    codes = {(x["keyword"], x["code"]) for x in w}
    assert ("prezzo", "generic") in codes and ("acme", "brand") in codes
    saved = client.put(f"/projects/{pid}/themes/manual", json=body).json()
    assert ("prezzo", "generic") in {(x["keyword"], x["code"]) for x in saved["warnings"]}
    db.expire_all()
    row = db.get(ProjectThemes, saved["tax_id"])
    assert any(x["code"] == "generic" for x in row.meta["warnings"])


def test_suggest_cached(client, db_engine, db_org_id, text_spy):
    pid = _seed(db_engine, db_org_id, _texts(60))
    first = client.get(f"/projects/{pid}/themes/suggest-keywords?seed=mutuo").json()
    text_spy.rows, text_spy.queries = 0, []
    again = client.get(f"/projects/{pid}/themes/suggest-keywords?seed=mutuo").json()
    assert again == first and text_spy.queries == []
    # altro seed: risposta nuova, ma il campione viene dalla cache (nessuna lettura del testo)
    other = client.get(f"/projects/{pid}/themes/suggest-keywords?seed=consegna").json()
    assert other["terms"] != first["terms"] and text_spy.queries == []
    # stesso seed scritto diversamente = stessa chiave
    assert client.get(f"/projects/{pid}/themes/suggest-keywords?seed=%20Mutuo%20,").json() == first


def test_suggest_cache_invalidated_by_new_data(client, db_engine, db_org_id, db):
    pid = _seed(db_engine, db_org_id, _texts(30))
    a = client.get(f"/projects/{pid}/themes/suggest-keywords").json()
    db.add_all([Mention(project_id=pid, text="nuovissima parola esclusiva") for _ in range(5)])
    db.commit()
    b = client.get(f"/projects/{pid}/themes/suggest-keywords").json()
    assert b["sample_size"] == a["sample_size"] + 5
    assert "esclusiva" in _terms(b["terms"])


def test_suggest_theme_id_seed_and_used_words_excluded(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, _texts(50))
    saved = client.put(f"/projects/{pid}/themes/manual", json=TAXO).json()
    tid = next(t["id"] for t in saved["themes"] if t["name"] == "Mutui")
    r = client.get(f"/projects/{pid}/themes/suggest-keywords?theme_id={tid}")
    assert r.status_code == 200
    terms = _terms(r.json()["terms"])
    assert terms and "mutuo" not in terms and "consegna" not in terms
    assert "corriere" not in terms     # compare solo con "consegna", non coi testi del seed
    assert client.get(f"/projects/{pid}/themes/suggest-keywords?theme_id=nope").status_code == 404


def test_suggest_limit_422(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, _texts(5))
    assert client.get(f"/projects/{pid}/themes/suggest-keywords?limit=0").status_code == 422
    assert client.get(f"/projects/{pid}/themes/suggest-keywords?limit=51").status_code == 422
    assert client.get(f"/projects/{pid}/themes/suggest-keywords?limit=50").status_code == 200


def test_suggest_empty_project(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, [])
    r = client.get(f"/projects/{pid}/themes/suggest-keywords").json()
    assert r == {"terms": [], "sample_size": 0, "exact": True}
    p = client.post(f"/projects/{pid}/themes/manual/preview", json=TAXO).json()
    assert p["total"] == 0 and p["pct"] == 0.0


def test_suggest_and_preview_cross_org_404(raw_client, db_engine):
    from tests.test_themes_manual_api import _member_session
    _, cookie = _member_session(db_engine)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        o = Organization(name="Other"); s.add(o); s.commit(); other = o.id
    pid = _seed(db_engine, other, _texts(5))
    raw_client.cookies.set("ri_session", cookie)
    assert raw_client.get(f"/projects/{pid}/themes/suggest-keywords").status_code == 404
    assert raw_client.post(f"/projects/{pid}/themes/manual/preview", json=TAXO).status_code == 404


# --- Fix round 1 ------------------------------------------------------------------------------

def test_suggest_seed_bounded_422(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, _texts(5))
    many = ",".join(f"parola{i:02d}" for i in range(31))
    assert client.get(f"/projects/{pid}/themes/suggest-keywords?seed={many}").status_code == 422
    assert client.get(f"/projects/{pid}/themes/suggest-keywords?seed=ab").status_code == 422
    assert client.get(f"/projects/{pid}/themes/suggest-keywords?seed={'x' * 61}").status_code == 422
    ok = ",".join(f"parola{i:02d}" for i in range(30))
    assert client.get(f"/projects/{pid}/themes/suggest-keywords?seed={ok}").status_code == 200


def test_sample_over_byte_budget_is_not_cached(db_engine, db_org_id, db, monkeypatch, text_spy):
    monkeypatch.setattr(theme_manual, "_SAMPLE_CACHE_MAX_BYTES", 1000)
    pid = _seed(db_engine, db_org_id, _texts(50))
    a = theme_manual.text_sample(db, pid)
    text_spy.queries = []
    assert theme_manual.text_sample(db, pid) == a   # stesso risultato…
    assert text_spy.queries                         # …ma riletto: sopra il budget non si tiene in cache
    monkeypatch.setattr(theme_manual, "_SAMPLE_CACHE_MAX_BYTES", 10 ** 9)
    theme_manual.text_sample(db, pid)
    text_spy.queries = []
    theme_manual.text_sample(db, pid)
    assert text_spy.queries == []


def test_sample_cache_holds_two_projects():
    assert graph_cache.theme_sample._maxsize == 2
