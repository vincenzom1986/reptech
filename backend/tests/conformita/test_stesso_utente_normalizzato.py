"""«Stesso utente» ovunque: fonte senza maiuscole né spazi ai bordi + account senza `@` iniziale,
senza maiuscole né spazi ai bordi. Un autore vuoto (anche fatto solo di spazi o di `@`) non è
nessuno: non è lo stesso utente di un altro autore vuoto. Risultati attesi calcolati a mano."""
from datetime import datetime, timedelta, timezone

import pytest

from app.reptech import analytics as ra
from app.reptech.interlocutions import detect_outcomes
from tests.conformita import ricalcolo
from tests.conformita.scenari import T0, il, riga, up

U = timezone.utc


# --- conteggio degli utenti (analytics) ---

@pytest.mark.requisito("RF-SOCIAL-OBB-015")
def test_anna_Anna_e_chiocciola_anna_sulla_stessa_fonte_sono_un_utente():
    righe = [riga(1, autore="Anna"), riga(2, autore="anna", ente="abc"), riga(3, autore="@anna"),
             riga(4, autore=" anna ")]
    a = ra.social(righe, {})["posts"]["authors"]
    assert (a["users"], a["multi_post_users"], a["multi_entity_users"], a["avg_posts_per_user"]) == (1, 1, 1, 4.0)
    # la forma mostrata è la più frequente («anna», due volte dopo lo strip)
    assert a["top"] == [{"author": "anna", "channel": "Twitter", "posts": 4, "entities": ["abc", "xyz"]}]


@pytest.mark.requisito("RF-SOCIAL-OBB-015")
def test_a_parita_si_mostra_la_forma_del_primo_post_qualunque_sia_lordine_delle_righe():
    righe = [riga(1, autore="Anna", quando=T0), riga(2, autore="@anna", quando=T0 + timedelta(hours=1))]
    for ordine in (righe, list(reversed(righe))):
        assert ra.social(ordine, {})["posts"]["authors"]["top"][0]["author"] == "Anna"


@pytest.mark.requisito("RF-SOCIAL-OBB-015")
def test_autore_vuoto_o_solo_chiocciola_non_e_un_utente():
    righe = [riga(1, autore=""), riga(2, autore="  "), riga(3, autore="@"), riga(4, autore=" @ ")]
    a = ra.social(righe, {})["posts"]["authors"]
    assert (a["users"], a["top"]) == (0, [])


# --- esito: autore vuoto ---

@pytest.mark.requisito("RF-SOCIAL-OBB-008")
def test_due_autori_vuoti_non_sono_lo_stesso_utente():
    for vuoto in ("", "  ", "@", " @"):
        assert detect_outcomes([il(1, autore=vuoto)], {}, [], [up(20, autore=vuoto)], {}) == {}
    # con risposta: nessun seguito collegato dell'autore vuoto, quindi «non determinato»
    from tests.conformita.scenari import ep
    o = detect_outcomes([il(1, autore="@", ext="E1")], {1: (10, "metadata")}, [ep(10, padre="E1", cita=())],
                        [up(20, autore="@")], {})
    assert o[1]["outcome"] == "non_determinato"


@pytest.mark.requisito("RF-SOCIAL-OBB-008")
def test_lo_stesso_utente_scritto_diversamente_resta_lo_stesso_nelle_regole_pure():
    assert detect_outcomes([il(1, autore="Anna")], {}, [], [up(20, autore="@anna")], {})[1]["outcome"] == "positivo"


# --- esito su database: i post successivi si caricano per forma normalizzata ---

def _progetto(db, db_org_id, post):
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    ids = {k: add(db, pid, ds, testo, author=autore, channel=canale, at=quando, **kw)
           for k, (testo, autore, canale, quando, kw) in post.items()}
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("neutro", (), False)))
    run_interlocutions(db, pid)
    return pid, ids, {x.mention_id: x for x in db.query(Interlocution).filter_by(project_id=pid)}


@pytest.mark.requisito("RF-SOCIAL-OBB-008")
def test_grazie_di_anna_in_risposta_a_Anna_da_esito_positivo(db, db_org_id):
    pid, ids, r = _progetto(db, db_org_id, {
        "domanda": ("@bancaxyz conto bloccato KO", "Anna", "Twitter", datetime(2026, 5, 4, 9, tzinfo=U),
                    {"external_id": "A1"}),
        "risposta": ("@anna verifichiamo subito", "bancaxyz", "Twitter", datetime(2026, 5, 4, 10, tzinfo=U),
                     {"external_id": "R1", "parent_external_id": "A1"}),
        "grazie": ("grazie, risolto", "anna", "twitter ", datetime(2026, 5, 4, 12, tzinfo=U),
                   {"parent_external_id": "R1"}),
    })
    i = r[ids["domanda"]]
    assert (i.response_mention_id, i.outcome, i.outcome_mention_id) == (ids["risposta"], "positivo", ids["grazie"])
    assert i.resolution_minutes == 180.0                                 # 9:00 → 12:00


@pytest.mark.requisito("RF-SOCIAL-OBB-008")
def test_post_di_un_altro_account_con_nome_simile_non_si_carica(db, db_org_id):
    pid, ids, r = _progetto(db, db_org_id, {
        "domanda": ("@bancaxyz conto bloccato KO", "Anna", "Twitter", datetime(2026, 5, 4, 9, tzinfo=U),
                    {"external_id": "A1"}),
        "risposta": ("@anna verifichiamo subito", "bancaxyz", "Twitter", datetime(2026, 5, 4, 10, tzinfo=U),
                     {"external_id": "R1", "parent_external_id": "A1"}),
        "altro": ("grazie, risolto", "annamaria", "Twitter", datetime(2026, 5, 4, 12, tzinfo=U),
                  {"parent_external_id": "R1"}),
        "altra_fonte": ("grazie, risolto", "anna", "Facebook", datetime(2026, 5, 4, 12, tzinfo=U),
                        {"parent_external_id": "R1"}),
    })
    assert r[ids["domanda"]].outcome == "non_determinato"


# --- secondo calcolo e file degli indicatori sullo stesso caso ---

@pytest.mark.requisito("RF-SOCIAL-OBB-015")
def test_utenti_distinti_nel_file_e_nel_secondo_calcolo(db, db_org_id):
    from app.reptech import indicators
    pid, ids, _ = _progetto(db, db_org_id, {
        k: (f"@bancaxyz conto {k}", autore, canale, datetime(2026, 5, 4 + n, 9, tzinfo=U), {})
        for n, (k, autore, canale) in enumerate([("a", "Anna", "Twitter"), ("b", "anna", "twitter"),
                                                 ("c", "@anna ", "Twitter"), ("d", "anna", "Facebook"),
                                                 ("e", "@", "Twitter"), ("f", " ", "Twitter")])})
    _, righe, _ = indicators.build(db, pid, "social", "2026-05")
    sistema = next(x for x in righe if x["ente"] == indicators.SYSTEM_KEY)
    # anna di Twitter (3 post, scritta in tre modi), anna di Facebook; gli autori vuoti non contano
    atteso = {"utenti_distinti": 2, "utenti_con_piu_post": 1}
    assert {k: sistema[k] for k in atteso} == atteso
    calcolato = ricalcolo.social(db, pid, "2026-05")
    assert {k: calcolato[k] for k in atteso} == atteso
