"""Indicatori del file news per ente: articoli, quota su tematiche di tutela, score medio di tutela e
giudizio corrispondente, ripartizione per giudizio di tutti gli articoli e dei soli articoli di tutela
(decisione I20), ambiti principali; stessi valori della dashboard."""
import pytest

from app.reptech import analytics as ra
from app.reptech.core.labels import SENTIMENT_CLASSES
from app.reptech.indicators import NEWS_COLUMNS, SYSTEM_KEY, news_row
from tests.conformita.scenari import articolo

pytestmark = pytest.mark.requisito("RF-NEWS-OBB-006")

META = {"xyz": {"name": "Banca XYZ", "abi": "01234", "category": "banca"}}
NOMI = {"truffe": "Truffe", "conti": "Conti"}
TUTELA = [f"articoli_tutela_{c.replace(' ', '_')}" for c in SENTIMENT_CLASSES]


def _articoli():
    return [articolo(1, giudizio="fortemente negativo", score=-0.8, ambito="truffe"),
            articolo(2, giudizio="negativo", score=-0.4, ambito="truffe"),
            articolo(3, giudizio="positivo", score=0.5, ambito="conti"),
            articolo(4, giudizio="neutro", score=0.0),
            articolo(5, giudizio="positivo", score=0.5)]


def _riga(chiave="xyz"):
    return news_row(_articoli(), chiave, META, NOMI, {}, [])


def test_articoli_e_quota_di_tutela():
    """5 articoli, 3 su tematiche di tutela: quota 60%."""
    r = _riga()
    assert (r["articoli"], r["articoli_tutela"], r["articoli_tutela_pct"]) == (5, 3, 60.0)


def test_score_medio_di_tutela_e_giudizio():
    """Score medio dei soli articoli di tutela (-0,7/3 arrotondato a -0,23) e giudizio corrispondente."""
    r = _riga()
    assert r["score_medio_tutela"] == -0.23
    assert r["giudizio_medio_tutela"] == "negativo"
    assert r["score_medio"] == -0.04                                       # (-0,8 - 0,4 + 0,5 + 0 + 0,5) / 5


def test_ripartizione_per_giudizio_di_tutti_gli_articoli():
    """Le colonne n_<classe> contano tutti e 5 gli articoli."""
    r = _riga()
    assert [r[f"n_{c.replace(' ', '_')}"] for c in SENTIMENT_CLASSES] == [1, 1, 1, 2, 0]


def test_ripartizione_per_giudizio_dei_soli_articoli_di_tutela():
    """Le colonne articoli_tutela_<classe> contano i soli 3 articoli di tutela (I20)."""
    r = _riga()
    assert {k: r[k] for k in TUTELA} == {
        "articoli_tutela_fortemente_negativo": 1, "articoli_tutela_negativo": 1, "articoli_tutela_neutro": 0,
        "articoli_tutela_positivo": 1, "articoli_tutela_fortemente_positivo": 0}


def test_colonne_di_tutela_nel_file_dopo_quelle_per_giudizio():
    """Le cinque colonne di tutela sono nel file subito dopo le n_<classe>, con la loro descrizione."""
    nomi = [k for k, _ in NEWS_COLUMNS]
    i = nomi.index("n_fortemente_positivo")
    assert nomi[i + 1:i + 6] == TUTELA
    desc = dict(NEWS_COLUMNS)
    assert desc["articoli_tutela_neutro"] == "Articoli su tematiche di tutela con giudizio 'neutro'"


def test_ambiti_principali_con_conteggi():
    """Gli ambiti più diffusi con il numero di articoli."""
    assert _riga()["topic_principali"] == "Truffe (2); Conti (1)"


@pytest.mark.parametrize("chiave", ["xyz", SYSTEM_KEY])
def test_il_file_coincide_con_la_dashboard(chiave):
    """Ogni valore della riga del file è quello di `analytics.news` sugli stessi articoli."""
    r = _riga(chiave)
    d = ra.news(_articoli(), {})
    t = d["totals"]
    assert (r["articoli"], r["articoli_tutela"], r["articoli_tutela_pct"], r["score_medio"],
            r["score_medio_tutela"]) == (t["articles"], t["tutela"], t["tutela_pct"], t["avg_score"],
                                         t["avg_score_tutela"])
    assert [r[f"n_{c.replace(' ', '_')}"] for c in SENTIMENT_CLASSES] == [s["count"] for s in d["sentiment"]]
    assert [r[k] for k in TUTELA] == [t["sentiment_tutela"][c] for c in SENTIMENT_CLASSES]


# --- articolo che nomina due enti (I4, I16) ---------------------------------------------------------

META2 = {**META, "abc": {"name": "Banca ABC", "abi": "05678", "category": "banca"}}


def _articolo_a_due_enti():
    """Un solo articolo: verso «xyz» (ente principale) fortemente negativo −0,8 sulle truffe, verso
    «abc» positivo 0,5 senza ambito. Una riga per valutazione, come da `analytics.fetch_rows` (I16)."""
    return [articolo(1, giudizio="fortemente negativo", score=-0.8, ambito="truffe"),
            articolo(1, ente="abc", giudizio="positivo", score=0.5, principale=False)]


def test_articolo_a_due_enti_conta_per_ciascun_ente():
    """L'articolo è nella riga di ciascun ente nominato, con il giudizio verso quell'ente (I16, D7)."""
    righe = _articolo_a_due_enti()
    xyz = news_row([r for r in righe if r.target_entity == "xyz"], "xyz", META2, NOMI, {}, [])
    abc = news_row([r for r in righe if r.target_entity == "abc"], "abc", META2, NOMI, {}, [])
    assert (xyz["articoli"], xyz["articoli_tutela"], xyz["n_fortemente_negativo"], xyz["score_medio"]) == \
        (1, 1, 1, -0.8)
    assert (abc["articoli"], abc["articoli_tutela"], abc["n_positivo"], abc["score_medio"]) == (1, 0, 1, 0.5)


def test_riga_di_sistema_conta_l_articolo_una_volta_e_i_giudizi_per_valutazione():
    """Riga di sistema (D8): un articolo, di tutela (almeno una valutazione con un ambito), quota 100%;
    giudizi e score per valutazione: due giudizi, score medio (−0,8 + 0,5) / 2 = −0,15; score di tutela
    sulle sole valutazioni con ambito. Ambiti sulle valutazioni, quote sul loro numero; stessi valori
    nella dashboard."""
    righe = _articolo_a_due_enti()
    s = news_row(righe, SYSTEM_KEY, META2, NOMI, {}, [])
    assert (s["articoli"], s["articoli_tutela"], s["articoli_tutela_pct"]) == (1, 1, 100.0)
    assert (s["n_fortemente_negativo"], s["n_positivo"], s["score_medio"]) == (1, 1, -0.15)
    assert (s["score_medio_tutela"], s["articoli_tutela_fortemente_negativo"], s["articoli_tutela_positivo"]) == \
        (-0.8, 1, 0)
    assert s["topic_principali"] == "Truffe (1)"
    d = ra.news(righe, {})
    assert [(a["topic"], a["count"], a["pct"]) for a in d["ambiti"]] == [("truffe", 1, 50.0), ("__none__", 1, 50.0)]
    assert (d["totals"]["articles"], d["totals"]["avg_score"]) == (s["articoli"], s["score_medio"])
