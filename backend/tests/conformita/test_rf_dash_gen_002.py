"""Aggregazione degli indicatori su più enti (sistema, categoria, canale): si sommano i contenuti, non
si fa la media delle medie degli enti. Valori attesi calcolati a mano."""
from datetime import datetime, timezone

import pytest

from app.reptech import analytics as ra
from tests.conformita.scenari import articolo, interloc, per_coppia, riga

pytestmark = pytest.mark.requisito("RF-WEB-DASH-GEN-OBB-002")
U = timezone.utc


# --- regole pure: analytics.social e analytics.news sulle righe di più enti -----------------------

def _post():
    """Ente A («xyz») con 3 post a -0,8, ente B («abc») con 1 post a 0,4."""
    return [riga(1, ente="xyz", giudizio="fortemente negativo", score=-0.8),
            riga(2, ente="xyz", giudizio="fortemente negativo", score=-0.8),
            riga(3, ente="xyz", giudizio="fortemente negativo", score=-0.8),
            riga(4, ente="abc", giudizio="positivo", score=0.4)]


def _interlocuzioni():
    """A: 3 interlocuzioni, 2 con risposta in 10 e 30 minuti; B: 1 interlocuzione con risposta in 200."""
    righe = [riga(n, ente="xyz", interlocuzione=True) for n in (1, 2, 3)] + \
            [riga(4, ente="abc", interlocuzione=True)]
    inter = per_coppia(interloc(1, risposta=11, minuti=10.0), interloc(2, risposta=12, minuti=30.0),
                       interloc(3), interloc(4, risposta=14, minuti=200.0, ente="abc"))
    return righe, inter


def test_score_medio_di_sistema_sui_post_non_media_delle_medie():
    """Score medio di sistema (-2,4 + 0,4) / 4 = -0,5, non la media delle medie degli enti (-0,2)."""
    p = ra.social(_post(), {})["posts"]
    assert (p["total"], p["avg_score"]) == (4, -0.5)
    per_ente = {e["entity"]: e["avg_score"] for e in ra.entities_table(_post(), {}, {})}
    assert per_ente == {"xyz": -0.8, "abc": 0.4}


def test_conteggi_di_sistema_somma_degli_enti():
    """Post di sistema = 3 + 1 = 4; interlocuzioni di sistema = 3 + 1 = 4."""
    assert ra.social(_post(), {})["posts"]["total"] == 4
    assert ra.social(*_interlocuzioni())["interlocutions"]["total"] == 4


def test_tempo_medio_di_risposta_di_sistema_sulle_risposte():
    """Tempo medio di prima risposta di sistema (10 + 30 + 200) / 3 = 80, non la media delle medie (110)."""
    i = ra.social(*_interlocuzioni())["interlocutions"]
    assert (i["avg_first_response_minutes"], i["avg_first_response_minutes_all"]) == (80.0, 80.0)
    per_ente = {e["entity"]: e["avg_first_response_minutes"] for e in ra.entities_table(*_interlocuzioni(), {})}
    assert per_ente == {"xyz": 20.0, "abc": 200.0}


def test_quota_con_risposta_di_sistema_rapporto_di_somme():
    """Interlocuzioni con risposta 3 su 4 = 75%, non la media delle quote degli enti (66,7% e 100%)."""
    i = ra.social(*_interlocuzioni())["interlocutions"]
    assert (i["explicit_answered"], i["explicit_answered_pct"], i["answered_pct"]) == (3, 75.0, 75.0)
    per_ente = {e["entity"]: e["response_rate"] for e in ra.entities_table(*_interlocuzioni(), {})}
    assert per_ente == {"xyz": 66.7, "abc": 100.0}


def test_news_score_medio_di_tutela_di_sistema_sugli_articoli():
    """Score medio di tutela di sistema sui 4 articoli (-2,4 + 0,4) / 4 = -0,5, non la media delle medie (-0,2)."""
    arts = [articolo(1, ente="xyz", giudizio="fortemente negativo", score=-0.8, ambito="truffe"),
            articolo(2, ente="xyz", giudizio="fortemente negativo", score=-0.8, ambito="truffe"),
            articolo(3, ente="xyz", giudizio="fortemente negativo", score=-0.8, ambito="conti"),
            articolo(4, ente="abc", giudizio="positivo", score=0.4, ambito="conti")]
    t = ra.news(arts, {})["totals"]
    assert (t["articles"], t["tutela"], t["avg_score_tutela"], t["avg_score"]) == (4, 4, -0.5, -0.5)
    assert ra.news(arts[:3], {})["totals"]["avg_score_tutela"] == -0.8
    assert ra.news(arts[3:], {})["totals"]["avg_score_tutela"] == 0.4


# --- su database: filtri per categoria e per canale della pagina Social --------------------------

TESTI = {"pessimo": ("fortemente negativo", -0.8), "buono": ("positivo", 0.4),
         "ottimo": ("fortemente positivo", 0.8), "lento": ("negativo", -0.4)}


@pytest.fixture
def progetto(db, db_org_id):
    """Enti del Dizionario di prova: «xyz» e «abc» banche, «pay» istituto di pagamento.
      xyz  Twitter   3 post a -0,8
      abc  Twitter   1 post a  0,4
      pay  Twitter   1 post a  0,8
      pay  Facebook  1 post a -0,4
    """
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    at = datetime(2026, 5, 4, 9, tzinfo=U)
    for n in range(3):
        add(db, pid, ds, "@bancaxyz servizio pessimo", author=f"x{n}", at=at)
    add(db, pid, ds, "@banca_abc servizio buono", author="a0", at=at)
    add(db, pid, ds, "PayFast servizio ottimo", author="p0", at=at)
    add(db, pid, ds, "PayFast servizio lento", author="p1", channel="Facebook", at=at)
    run_entities(db, pid)

    def etichetta(it):
        parola = next(k for k in TESTI if k in it.text_masked)
        return TESTI[parola][0], (), False, TESTI[parola][1]
    run_classification(db, pid, FakeReptechClassifier(etichetta))
    return pid


def _post_e_score(client, pid, **filtri):
    p = client.get(f"/projects/{pid}/reptech/social", params=filtri).json()["posts"]
    return p["total"], p["avg_score"]


def test_su_database_sistema(client, progetto):
    """Sistema: 6 post, score medio (-2,4 + 0,4 + 0,8 - 0,4) / 6 = -0,27 (media delle medie -0,07)."""
    assert _post_e_score(client, progetto) == (6, -0.27)


def test_su_database_categoria(client, progetto):
    """Categoria «banca» (xyz e abc): 4 post, score medio (-2,4 + 0,4) / 4 = -0,5 (media delle medie -0,2)."""
    assert _post_e_score(client, progetto, categories="banca") == (4, -0.5)
    assert _post_e_score(client, progetto, categories="istituto di pagamento") == (2, 0.2)


def test_su_database_canale(client, progetto):
    """Canale Twitter (xyz, abc, pay): 5 post, score medio (-2,4 + 0,4 + 0,8) / 5 = -0,24 (media delle medie 0,13)."""
    assert _post_e_score(client, progetto, channels="Twitter") == (5, -0.24)
    assert _post_e_score(client, progetto, channels="Facebook") == (1, -0.4)
