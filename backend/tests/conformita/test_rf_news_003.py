"""Ambiti di tutela e topic generali degli articoli: ambiti del Dizionario Tematico ordinati per frequenza
con quota e parole chiave, topic generali dai cluster non supervisionati, articoli senza cluster; stessi
numeri nella dashboard (`analytics.news`) e nel file news (`indicators.news_row`)."""
import pytest

from app.reptech import analytics as ra
from app.reptech.indicators import SYSTEM_KEY, news_row
from tests.conformita.scenari import articolo

pytestmark = pytest.mark.requisito("RF-NEWS-OBB-003")

NOMI = {"truffe": "Truffe", "conti": "Conti"}
GENERALI = {1: {"label": "frodi online", "keywords": ["sms", "link"]},
            2: {"label": "costi dei conti", "keywords": ["canone", "commissioni"]}}
META = {"xyz": {"name": "Banca XYZ"}, "abc": {"name": "Banca ABC"}}


def _articoli(ente="xyz", base=0):
    return [articolo(base + 1, ente, ambito="truffe", parole=["truffa", "phishing"], generale=1),
            articolo(base + 2, ente, ambito="truffe", parole=["truffa"], generale=1),
            articolo(base + 3, ente, ambito="truffe", parole=["sms falso"], generale=1),
            articolo(base + 4, ente, ambito="conti", parole=["conto"], generale=2),
            articolo(base + 5, ente, ambito="conti", parole=["conto bloccato", "conto"], generale=2),
            articolo(base + 6, ente)]                                      # nessun ambito, nessun cluster


def test_ambiti_ordinati_per_frequenza_con_quota_sul_totale():
    """Gli ambiti vanno dal più frequente al meno frequente; gli articoli senza ambito in fondo; quote su 6."""
    d = ra.news(_articoli(), GENERALI)
    assert [(a["topic"], a["count"], a["pct"]) for a in d["ambiti"]] == \
        [("truffe", 3, 50.0), ("conti", 2, 33.3), ("__none__", 1, 16.7)]


def test_parole_chiave_per_ambito():
    """Per ogni ambito, le parole chiave che lo hanno fatto scattare, con il numero di articoli."""
    amb = {a["topic"]: a for a in ra.news(_articoli(), GENERALI)["ambiti"]}
    assert [(k["keyword"], k["count"]) for k in amb["truffe"]["keywords"]] == \
        [("truffa", 2), ("phishing", 1), ("sms falso", 1)]
    assert [(k["keyword"], k["count"]) for k in amb["conti"]["keywords"]] == [("conto", 2), ("conto bloccato", 1)]


def test_topic_generali_dai_cluster_e_articoli_senza_cluster():
    """I topic generali vengono dai cluster non supervisionati; l'articolo senza cluster è contato a parte."""
    d = ra.news(_articoli(), GENERALI)
    assert [(g["label"], g["keywords"], g["count"], g["pct"]) for g in d["general"]] == \
        [("frodi online", ["sms", "link"], 3, 50.0), ("costi dei conti", ["canone", "commissioni"], 2, 33.3)]
    assert d["totals"]["unassigned_general"] == 1


def test_file_news_coerente_con_la_dashboard():
    """Riga dell'ente e riga di sistema del file riportano gli stessi ambiti e topic generali."""
    righe = _articoli()
    for chiave in ("xyz", SYSTEM_KEY):
        r = news_row(righe, chiave, META, NOMI, GENERALI, [])
        assert r["topic_principali"] == "Truffe (3); Conti (2)"
        assert r["topic_generali_principali"] == "frodi online (3); costi dei conti (2)"
        assert (r["articoli"], r["articoli_tutela"], r["articoli_tutela_pct"]) == (6, 5, 83.3)


def test_con_due_enti_il_sistema_e_la_somma():
    """Con due enti e articoli diversi la riga di sistema somma gli articoli dei due. Un articolo che
    nomina entrambi conta una volta nel sistema (I16, D8): vedi RF-NEWS-OBB-006."""
    righe = _articoli("xyz") + _articoli("abc", base=10)
    sistema = news_row(righe, SYSTEM_KEY, META, NOMI, GENERALI, [])
    enti = [news_row([r for r in righe if r.target_entity == k], k, META, NOMI, GENERALI, []) for k in ("xyz", "abc")]
    assert sistema["topic_principali"] == "Truffe (6); Conti (4)"
    assert sistema["topic_generali_principali"] == "frodi online (6); costi dei conti (4)"
    assert sistema["articoli"] == sum(e["articoli"] for e in enti) == 12
    assert sistema["articoli_tutela"] == sum(e["articoli_tutela"] for e in enti) == 10
    assert ra.news(righe, GENERALI)["totals"]["unassigned_general"] == 2
