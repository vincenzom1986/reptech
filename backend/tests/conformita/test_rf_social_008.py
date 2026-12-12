"""Intento risolutivo dell'ente e soddisfazione dell'utente: dopo la risposta dell'ente e, per le
interlocuzioni senza risposta, dopo l'interlocuzione stessa."""
from datetime import timedelta

import pytest

from app.reptech.core.outcome import entity_signal, user_signal
from app.reptech.interlocutions import detect_outcomes
from tests.conformita.scenari import G, MIN, T0, ep, il, up

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-008")
RISP = T0 + timedelta(hours=2)


def _esito(successivi, risposte=None, reiterazioni=None):
    return detect_outcomes([il(1, ext="E1")], {1: (10, "metadata")},
                           risposte or [ep(10, ext="R10")], successivi, reiterazioni or {})[1]


def test_soddisfazione_dichiarata_dallutente():
    assert user_signal("grazie mille, tutto risolto", None) == "positivo"
    assert _esito([up(20, padre="R10")])["outcome"] == "positivo"


def test_la_negazione_prevale_sulla_parola_di_risoluzione():
    assert user_signal("non è stato risolto niente", "neutro") == "negativo"
    assert _esito([up(20, testo="ancora nulla, non è risolto", padre="R10")])["outcome"] == "negativo"


def test_conferma_dellente_vale_le_scuse_no():
    assert entity_signal("@anna siamo lieti che sia tutto risolto") == "positivo"
    assert entity_signal("@anna grazie per la segnalazione, ci scusiamo") is None


def test_vale_il_primo_segnale_decisivo_dopo_la_risposta():
    seguiti = [up(20, testo="ok", quando=RISP + timedelta(hours=1)),
               up(21, testo="ancora nulla", quando=RISP + timedelta(hours=2)),
               up(22, quando=RISP + timedelta(hours=3))]
    assert _esito(seguiti)["mention_id"] == 21


def test_finestra_di_quattordici_giorni_dalla_risposta():
    assert _esito([up(20, quando=RISP + 14 * G)])["outcome"] == "positivo"
    assert _esito([up(20, quando=RISP + 14 * G + MIN)])["outcome"] == "non_determinato"
    assert _esito([up(20, quando=RISP - MIN)])["outcome"] == "non_determinato"      # prima della risposta


def test_riapertura_sullo_stesso_argomento_e_negativa():
    assert _esito([up(20, testo="conto", giudizio="neutro")], reiterazioni={20: 1})["outcome"] == "negativo"


def test_grazie_dello_stesso_nome_su_unaltra_fonte_non_da_esito():
    # l'utente è fonte + account: «anna» su Facebook non è «anna» di Twitter, nemmeno se il suo post
    # porta lo stesso identificativo di padre o di thread (gli identificativi valgono dentro la fonte)
    assert _esito([up(20, canale="Facebook")])["outcome"] == "non_determinato"
    assert _esito([up(20, canale="Facebook", padre="R10")])["outcome"] == "non_determinato"
    o = detect_outcomes([il(1, ext="E1", thread="T1")], {1: (10, "metadata")}, [ep(10, ext="R10")],
                        [up(20, canale="Facebook", thread="T1")], {})
    assert o[1]["outcome"] == "non_determinato"
    # sulla stessa fonte lo stesso post chiude in positivo
    assert _esito([up(20, canale="twitter", padre="R10")])["outcome"] == "positivo"


# --- interlocuzioni senza risposta dell'ente: 14 giorni dall'interlocuzione, stessi segnali ---

def _senza_risposta(successivi, post_ente=(), reiterazioni=None, **kw):
    return detect_outcomes([il(1, ext="E1")], {}, list(post_ente), successivi, reiterazioni or {}, **kw)


def test_senza_risposta_lutente_ringrazia_esito_positivo():
    o = _senza_risposta([up(20)])                                   # «grazie, risolto» cinque ore dopo
    assert o == {1: {"outcome": "positivo", "mention_id": 20, "at": T0 + timedelta(hours=5),
                     "private_handoff": False,
                     # i tre tempi esistono solo dove c'è una risposta dell'ente
                     "intervention_id": None, "intervention_at": None, "entity_resolution_at": None,
                     "user_confirmation_at": None}}


def test_senza_risposta_il_problema_persiste_esito_negativo():
    o = _senza_risposta([up(20, testo="ancora nulla, non è risolto")])
    assert o[1]["outcome"] == "negativo" and o[1]["mention_id"] == 20


def test_senza_risposta_riapertura_sullo_stesso_argomento_e_negativa():
    o = _senza_risposta([up(20, testo="conto", giudizio="neutro")], reiterazioni={20: 1})
    assert o[1]["outcome"] == "negativo"


def test_senza_risposta_e_senza_segnali_resta_senza_esito():
    assert _senza_risposta([]) == {}                                # non «non determinato»
    assert _senza_risposta([up(20, testo="ok", giudizio="neutro")]) == {}
    assert _senza_risposta([up(20, autore="bruno")]) == {}          # altro utente
    assert _senza_risposta([up(20, canale="Facebook")]) == {}       # stesso nome, altra fonte
    assert _senza_risposta([up(20, ente="abc")]) == {}              # rivolto a un altro ente


def test_senza_risposta_finestra_di_quattordici_giorni_dallinterlocuzione():
    assert _senza_risposta([up(20, quando=T0 + 14 * G)])[1]["outcome"] == "positivo"
    assert _senza_risposta([up(20, quando=T0 + 14 * G + MIN)]) == {}
    assert _senza_risposta([up(20, quando=T0 - MIN)]) == {}         # prima dell'interlocuzione
    assert _senza_risposta([up(20, quando=T0)]) == {}               # stesso istante


def test_senza_risposta_vale_il_primo_segnale_decisivo():
    seguiti = [up(20, testo="ok", quando=T0 + timedelta(hours=1)),
               up(21, testo="ancora nulla", quando=T0 + timedelta(hours=2)),
               up(22, quando=T0 + timedelta(hours=3))]
    assert _senza_risposta(seguiti)[1]["mention_id"] == 21


def test_senza_risposta_reiterazione_su_altro_argomento_non_e_un_segnale():
    assert _senza_risposta([up(20, **_LAMENTELA)], interlocution_topics={20: "app"}) == {}
    assert _senza_risposta([up(20, padre="E1", **_LAMENTELA)], interlocution_topics={20: "app"})[1]["outcome"] == "negativo"


def test_senza_risposta_conferma_dellente_collegata_vale():
    # un post dell'ente che cita l'utente ma non è stato abbinato come risposta a questa interlocuzione
    conferma = ep(11, quando=T0 + 8 * G, testo="@anna siamo lieti che sia tutto risolto")
    o = _senza_risposta([], post_ente=[conferma])
    assert (o[1]["outcome"], o[1]["mention_id"]) == ("positivo", 11)
    assert _senza_risposta([], post_ente=[ep(11, quando=T0 + 8 * G, ente="abc",
                                             testo="@anna siamo lieti che sia tutto risolto")]) == {}


def test_senza_risposta_non_esiste_esito_in_privato():
    # il passaggio in privato si legge nella risposta abbinata: senza risposta non c'è
    invito = ep(11, quando=T0 + 8 * G, testo="@anna ci scriva in DM")
    assert _senza_risposta([], post_ente=[invito]) == {}
    assert _senza_risposta([up(20)], post_ente=[invito])[1]["private_handoff"] is False


def test_senza_risposta_senza_data_non_si_valuta():
    assert detect_outcomes([il(1, quando=None)], {}, [], [up(20)], {}) == {}


def test_con_e_senza_risposta_insieme_ciascuna_con_la_sua_finestra():
    # 1 ha risposta alle 11 (T0 + 2 ore); 2, di bruno, non ne ha
    casi = [il(1, ext="E1"), il(2, autore="bruno", ext="E2")]
    seguiti = [up(20, quando=T0 + timedelta(hours=1)),                  # anna, prima della risposta: ignorato
               up(21, autore="bruno", quando=T0 + timedelta(hours=1))]  # bruno, dopo la sua interlocuzione
    o = detect_outcomes(casi, {1: (10, "metadata")}, [ep(10, ext="R10")], seguiti, {})
    assert o[1]["outcome"] == "non_determinato"                         # con risposta: regola invariata
    assert (o[2]["outcome"], o[2]["mention_id"]) == ("positivo", 21)


def test_catena_su_database_esito_senza_risposta_e_senza_tempo_di_risoluzione(db, db_org_id):
    from datetime import datetime, timezone
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    U = timezone.utc
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    q1 = add(db, pid, ds, "@bancaxyz conto bloccato KO", author="anna", at=datetime(2026, 5, 4, 9, tzinfo=U))
    g1 = add(db, pid, ds, "@bancaxyz grazie, ora è tutto risolto", author="anna",
             at=datetime(2026, 5, 6, 9, tzinfo=U))                       # nessuna risposta dell'ente in mezzo
    q2 = add(db, pid, ds, "@bancaxyz conto bloccato KO", author="bruno", at=datetime(2026, 5, 4, 9, tzinfo=U))
    q3 = add(db, pid, ds, "@bancaxyz conto bloccato KO", author="carla", external_id="C1",
             at=datetime(2026, 5, 4, 9, tzinfo=U))
    add(db, pid, ds, "@carla verifichiamo subito", author="bancaxyz", parent_external_id="C1",
        at=datetime(2026, 5, 4, 10, tzinfo=U))
    add(db, pid, ds, "@bancaxyz grazie, ora è tutto risolto", author="carla", at=datetime(2026, 5, 4, 13, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("positivo", (), False)))
    assert run_interlocutions(db, pid) == 3
    r = {x.mention_id: x for x in db.query(Interlocution)}
    # senza risposta, l'utente ringrazia: esito positivo, nessun tempo di risoluzione, nessun «privato»
    assert (r[q1].response_mention_id, r[q1].outcome, r[q1].outcome_mention_id) == (None, "positivo", g1)
    assert (r[q1].resolution_minutes, r[q1].private_handoff, r[q1].match_method) == (None, False, "none")
    # senza risposta e senza seguito: resta senza esito
    assert (r[q2].response_mention_id, r[q2].outcome, r[q2].resolution_minutes) == (None, None, None)
    # con risposta: come prima, esito positivo e 240 minuti dall'apertura (9:00 → 13:00)
    assert (r[q3].outcome, r[q3].resolution_minutes) == ("positivo", 240.0)


_LAMENTELA = dict(testo="conto ancora bloccato, vergogna", giudizio="negativo")


def _esito_altro_argomento(successivi, **kw):
    return detect_outcomes([il(1, ext="E1")], {1: (10, "metadata")}, [ep(10, ext="R10")], successivi, {}, **kw)[1]


def test_interlocuzione_su_altro_argomento_non_e_un_segnale_di_esito():
    assert _esito_altro_argomento([up(20, **_LAMENTELA)], interlocution_topics={20: "app"})["outcome"] == "non_determinato"


def test_altro_argomento_ma_in_risposta_diretta_si_valuta_normalmente():
    assert _esito_altro_argomento([up(20, padre="R10", **_LAMENTELA)], interlocution_topics={20: "app"})["outcome"] == "negativo"


def test_senza_altro_argomento_il_post_negativo_verso_lente_resta_negativo():
    assert _esito_altro_argomento([up(20, **_LAMENTELA)])["outcome"] == "negativo"


# --- un'interlocuzione successiva dell'utente è un segnale per la precedente solo sullo stesso
# argomento (collegamento generico «stesso ente, stesso canale»); risposta diretta e thread restano ---

def _catena_di_interlocuzioni(casi, risposte=None, post_ente=()):
    """Come `run_interlocutions`: ogni interlocuzione è anche un post successivo dell'utente.
    `casi`: (id, giorni da T0, argomento, testo, giudizio)."""
    from app.reptech.interlocutions import find_reiterations
    ils = [il(i, quando=T0 + g * G, argomento=a) for i, g, a, _, _ in casi]
    ups = [up(i, quando=T0 + g * G, testo=t, giudizio=s) for i, g, _, t, s in casi]
    stesso = find_reiterations(ils, same_topic=True)
    return detect_outcomes(ils, risposte or {}, list(post_ente), ups, stesso,
                           interlocution_topics={i: a for i, _, a, _, _ in casi})


_APP_KO = ("l'app non funziona", "negativo")
_CONTO_KO = ("conto ancora bloccato, vergogna", "negativo")


def test_reiterazione_su_altro_argomento_non_chiude_in_negativo_linterlocuzione_intermedia():
    # A conti (giorno 0), B app (giorno 3), C conti (giorno 5); nessuna risposta
    o = _catena_di_interlocuzioni([(1, 0, "conti", "conto bloccato", "neutro"), (2, 3, "app", *_APP_KO),
                                   (3, 5, "conti", *_CONTO_KO)])
    assert (o[1]["outcome"], o[1]["mention_id"]) == ("negativo", 3)     # C riapre A sullo stesso argomento
    assert 2 not in o                                                     # C è su un altro argomento di B
    assert 3 not in o


def test_interlocuzione_su_altro_argomento_oltre_la_reiterazione_non_chiude_la_precedente():
    # giorno 10: fuori dalla finestra di reiterazione (7), dentro quella dell'esito (14)
    o = _catena_di_interlocuzioni([(1, 0, "conti", "conto bloccato", "neutro"), (2, 10, "app", *_APP_KO)])
    assert o == {}


def test_interlocuzione_sullo_stesso_argomento_oltre_la_reiterazione_resta_un_segnale():
    o = _catena_di_interlocuzioni([(1, 0, "conti", "conto bloccato", "neutro"), (2, 10, "conti", *_CONTO_KO)])
    assert (o[1]["outcome"], o[1]["mention_id"]) == ("negativo", 2)
    # con un segnale positivo, positivo
    o = _catena_di_interlocuzioni([(1, 0, "conti", "conto bloccato", "neutro"),
                                   (2, 10, "conti", "conto sbloccato, grazie", "positivo")])
    assert (o[1]["outcome"], o[1]["mention_id"]) == ("positivo", 2)


def test_interlocuzioni_senza_argomento_non_sono_sullo_stesso_argomento():
    o = _catena_di_interlocuzioni([(1, 0, None, "non va", "neutro"), (2, 10, None, *_CONTO_KO)])
    assert o == {}


def test_interlocuzione_su_altro_argomento_con_risposta_dellente():
    # A ha risposta (giorno 0, ore 11); B, app, al giorno 3 non dice nulla di A
    o = _catena_di_interlocuzioni([(1, 0, "conti", "conto bloccato", "neutro"), (2, 3, "app", *_APP_KO)],
                                  risposte={1: (10, "metadata")}, post_ente=[ep(10, ext="R10")])
    assert o[1]["outcome"] == "non_determinato"


def test_interlocuzione_su_altro_argomento_in_risposta_diretta_si_valuta():
    ils = [il(1, ext="E1"), il(2, quando=T0 + 3 * G, argomento="app")]
    o = detect_outcomes(ils, {}, [], [up(2, quando=T0 + 3 * G, padre="E1", **_LAMENTELA)], {},
                        interlocution_topics={1: "conti", 2: "app"})
    assert (o[1]["outcome"], o[1]["mention_id"]) == ("negativo", 2)


def test_post_dellutente_che_non_e_uninterlocuzione_resta_collegato():
    # stesso ente e stesso canale, ma non è un'interlocuzione: collegato come sempre
    o = detect_outcomes([il(1)], {}, [], [up(20, **_LAMENTELA)], {}, interlocution_topics={1: "conti"})
    assert (o[1]["outcome"], o[1]["mention_id"]) == ("negativo", 20)


def test_catena_su_database_altro_argomento_non_chiude_lintermedia(db, db_org_id):
    from datetime import datetime, timezone
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    U = timezone.utc
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    a = add(db, pid, ds, "@bancaxyz conto bloccato KO", author="anna", at=datetime(2026, 5, 4, 9, tzinfo=U))
    b = add(db, pid, ds, "@bancaxyz l'app non funziona KO", author="anna", at=datetime(2026, 5, 7, 9, tzinfo=U))
    c = add(db, pid, ds, "@bancaxyz conto ancora bloccato, vergogna KO", author="anna",
            at=datetime(2026, 5, 9, 9, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("neutro", (), False)))
    run_interlocutions(db, pid)
    r = {x.mention_id: x for x in db.query(Interlocution).filter_by(project_id=pid)}
    assert (r[a].outcome, r[a].outcome_mention_id) == ("negativo", c)
    assert (r[b].outcome, r[b].outcome_mention_id) == (None, None)
    assert r[c].outcome is None


# --- l'utente è fonte + account anche quando è l'ente a citarlo ---

def _conferma(canale):
    return ep(11, quando=RISP + G, canale=canale, testo="@anna siamo lieti che sia tutto risolto")


def test_conferma_dellente_che_cita_lo_stesso_nome_su_unaltra_fonte_non_da_esito():
    # «@anna» in un post dell'ente su Facebook è l'account Facebook, non «anna» di Twitter
    assert _esito([], risposte=[ep(10, ext="R10"), _conferma("Facebook")])["outcome"] == "non_determinato"
    o = _esito([], risposte=[ep(10, ext="R10"), _conferma(" twitter")])    # stessa fonte, scritta diversamente
    assert (o["outcome"], o["mention_id"]) == ("positivo", 11)


def test_senza_risposta_conferma_dellente_su_unaltra_fonte_non_da_esito():
    assert _senza_risposta([], post_ente=[_conferma("Facebook")]) == {}
    assert _senza_risposta([], post_ente=[_conferma("Twitter")])[1]["outcome"] == "positivo"


def test_conferma_dellente_nello_stesso_thread_resta_collegata():
    # il collegamento per thread non passa dal nome dell'account: resta com'è
    conferma = ep(11, quando=RISP + G, thread="T1", cita=(), testo="siamo lieti che sia tutto risolto")
    o = detect_outcomes([il(1, ext="E1", thread="T1")], {1: (10, "metadata")}, [ep(10, ext="R10"), conferma], [], {})
    assert o[1]["outcome"] == "positivo"


# --- la risposta dell'ente che dichiara la risoluzione dà l'esito positivo, salvo smentita ---

DICHIARA = "@anna abbiamo sistemato, il bonifico è partito"


def _dopo_dichiarazione(successivi, reiterazioni=None, testo=DICHIARA):
    return _esito(successivi, risposte=[ep(10, ext="R10", testo=testo)], reiterazioni=reiterazioni)


def test_risposta_che_dichiara_la_risoluzione_e_nientaltro_esito_positivo_dalla_risposta():
    assert entity_signal(DICHIARA) == "positivo"
    o = _dopo_dichiarazione([])
    assert (o["outcome"], o["mention_id"], o["at"]) == ("positivo", 10, RISP)
    assert o["entity_resolution_at"] == RISP and o["intervention_at"] == RISP


def test_risposta_che_dichiara_poi_messaggio_negativo_dellutente_il_giorno_dopo_esito_negativo():
    o = _dopo_dichiarazione([up(20, padre="R10", quando=RISP + G, **_LAMENTELA)])
    assert (o["outcome"], o["mention_id"], o["at"]) == ("negativo", 20, RISP + G)
    assert o["entity_resolution_at"] == RISP                     # la dichiarazione dell'ente resta


def test_risposta_che_dichiara_poi_reiterazione_sullo_stesso_argomento_esito_negativo():
    o = _dopo_dichiarazione([up(20, quando=RISP + G, testo="conto", giudizio="neutro")], reiterazioni={20: 1})
    assert (o["outcome"], o["mention_id"]) == ("negativo", 20)


def test_risposta_che_dichiara_poi_grazie_esito_positivo_dalla_risposta():
    o = _dopo_dichiarazione([up(20, padre="R10")])
    assert (o["outcome"], o["mention_id"], o["at"]) == ("positivo", 10, RISP)
    assert o["user_confirmation_at"] == T0 + timedelta(hours=5)


def test_risposta_che_dichiara_grazie_e_poi_smentita_esito_negativo():
    o = _dopo_dichiarazione([up(20, padre="R10"),
                             up(21, padre="R10", quando=RISP + 2 * G, **_LAMENTELA)])
    assert (o["outcome"], o["mention_id"]) == ("negativo", 21)


def test_smentita_oltre_la_finestra_dellesito_non_conta():
    o = _dopo_dichiarazione([up(20, padre="R10", quando=RISP + 14 * G + MIN, **_LAMENTELA)])
    assert (o["outcome"], o["mention_id"]) == ("positivo", 10)


def test_risposta_di_cortesia_poi_grazie_come_prima():
    o = _esito([up(20, padre="R10")])
    assert (o["outcome"], o["mention_id"]) == ("positivo", 20)


def test_risposta_che_dichiara_la_risoluzione_su_database_tempo_di_risoluzione_uguale_alla_risposta(db, db_org_id):
    from datetime import datetime, timezone
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import add, make_project, upload

    U = timezone.utc
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    q = add(db, pid, ds, "@bancaxyz bonifico fermo KO", author="anna", external_id="A1",
            at=datetime(2026, 5, 4, 9, tzinfo=U))
    r = add(db, pid, ds, DICHIARA, author="bancaxyz", parent_external_id="A1", at=datetime(2026, 5, 4, 10, 30, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("neutro", (), False)))
    run_interlocutions(db, pid)
    i = db.query(Interlocution).filter_by(project_id=pid, mention_id=q).one()
    assert (i.outcome, i.outcome_mention_id, i.response_mention_id) == ("positivo", r, r)
    assert i.resolution_minutes == i.response_minutes == i.entity_resolution_minutes == 90.0
