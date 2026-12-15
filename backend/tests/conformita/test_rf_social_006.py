"""Reiterazioni: stesso utente, stesso ente, entro 7 giorni da ciascun invio. L'utente è la coppia
fonte + account: lo stesso nome su due fonti diverse sono due utenti. L'argomento non entra nella
regola; a parte si conta quante reiterazioni sono sullo stesso argomento."""
import pytest

from app.reptech.interlocutions import find_reiterations
from tests.conformita.scenari import G, MIN, T0, il

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-006")


def test_argomento_diverso_e_comunque_reiterazione():
    casi = [il(1), il(2, quando=T0 + G, argomento="truffe")]
    assert find_reiterations(casi) == {2: 1}
    assert find_reiterations(casi, same_topic=True) == {}


def test_sette_giorni_esatti_dentro_un_minuto_dopo_fuori():
    assert find_reiterations([il(1), il(2, quando=T0 + 7 * G)]) == {2: 1}
    assert find_reiterations([il(1), il(2, quando=T0 + 7 * G + MIN)]) == {}


def test_la_finestra_riparte_da_ciascun_invio():
    casi = [il(1), il(2, quando=T0 + 6 * G), il(3, quando=T0 + 12 * G), il(4, quando=T0 + 30 * G)]
    assert find_reiterations(casi) == {2: 1, 3: 2}          # 3 è a 12 giorni da 1 ma a 6 da 2


def test_altro_utente_o_altro_ente_non_contano():
    casi = [il(1), il(2, quando=T0 + G, ente="abc"), il(3, quando=T0 + G, autore="bruno")]
    assert find_reiterations(casi) == {}


def test_stesso_nome_su_due_fonti_non_e_lo_stesso_utente():
    casi = [il(1, canale="Twitter"), il(2, quando=T0 + G, canale="Facebook")]
    assert find_reiterations(casi) == {}
    assert find_reiterations(casi, same_topic=True) == {}


def test_stesso_nome_sulla_stessa_fonte_e_lo_stesso_utente():
    casi = [il(1, canale="Twitter"), il(2, quando=T0 + G, canale="Twitter")]
    assert find_reiterations(casi) == {2: 1}
    assert find_reiterations(casi, same_topic=True) == {2: 1}
    # la fonte si confronta senza badare a maiuscole e spazi
    assert find_reiterations([il(1, canale="Twitter"), il(2, quando=T0 + G, canale=" twitter ")]) == {2: 1}


def test_la_catena_non_attraversa_le_fonti():
    # 1 e 3 su Twitter, 2 su Facebook: 3 riapre 1 (stessa fonte), non 2 che è più recente
    casi = [il(1, canale="Twitter"), il(2, quando=T0 + G, canale="Facebook"), il(3, quando=T0 + 2 * G)]
    assert find_reiterations(casi) == {3: 1}


def test_ogni_reiterazione_punta_alla_piu_recente_precedente():
    casi = [il(1), il(2, quando=T0 + G, argomento="truffe"), il(3, quando=T0 + 2 * G)]
    assert find_reiterations(casi) == {2: 1, 3: 2}
    assert find_reiterations(casi, same_topic=True) == {3: 1}   # stesso argomento di 1, non di 2


def test_stesso_argomento_e_sempre_un_sottoinsieme():
    casi = [il(1), il(2, quando=T0 + G, argomento="truffe"), il(3, quando=T0 + 2 * G),
            il(4, quando=T0 + 3 * G, argomento="app")]
    assert set(find_reiterations(casi, same_topic=True)) <= set(find_reiterations(casi))


def test_stesso_istante_o_senza_data_o_senza_autore_non_contano():
    assert find_reiterations([il(1), il(2)]) == {}
    assert find_reiterations([il(1), il(2, quando=None)]) == {}
    assert find_reiterations([il(1, autore=""), il(2, autore="", quando=T0 + G)]) == {}


def test_catena_completa_salva_entrambe_le_letture_e_lesito_segue_largomento(db, db_org_id):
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
    q1 = add(db, pid, ds, "@bancaxyz conto bloccato, aiuto", author="anna", external_id="A1",
             at=datetime(2026, 5, 4, 9, tzinfo=U))
    add(db, pid, ds, "@anna verifichiamo subito", author="bancaxyz", parent_external_id="A1",
        at=datetime(2026, 5, 4, 10, tzinfo=U))
    q2 = add(db, pid, ds, "@bancaxyz ho ricevuto un sms falso, è una truffa?", author="anna",
             at=datetime(2026, 5, 6, 9, tzinfo=U))                      # altro argomento
    q3 = add(db, pid, ds, "@bancaxyz il conto bloccato è ancora lì", author="anna",
             at=datetime(2026, 5, 20, 9, tzinfo=U))                     # oltre 7 giorni da q2
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("negativo", (), True)))
    assert run_interlocutions(db, pid) == 3
    r = {x.mention_id: x for x in db.query(Interlocution)}
    assert r[q2].reiteration_of == r[q1].id and r[q2].reiteration_same_topic is False
    assert r[q1].reiteration_of is None and r[q3].reiteration_of is None
    # q2 riapre verso lo stesso ente ma su un altro argomento: non è un esito negativo di q1
    assert r[q1].outcome == "non_determinato"


def test_catena_su_database_la_reiterazione_sullo_stesso_argomento_e_marcata_e_chiude_in_negativo(db, db_org_id):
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
    q1 = add(db, pid, ds, "@bancaxyz conto bloccato, aiuto", author="anna", external_id="A1",
             at=datetime(2026, 5, 4, 9, tzinfo=U))
    add(db, pid, ds, "@anna verifichiamo subito", author="bancaxyz", parent_external_id="A1",
        at=datetime(2026, 5, 4, 10, tzinfo=U))
    q2 = add(db, pid, ds, "@bancaxyz ho ricevuto un sms falso, è una truffa?", author="anna",
             at=datetime(2026, 5, 6, 9, tzinfo=U))                      # altro argomento
    q3 = add(db, pid, ds, "@bancaxyz il conto bloccato è sempre lì", author="anna",
             at=datetime(2026, 5, 8, 9, tzinfo=U))                      # di nuovo l'argomento di q1
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("neutro", (), True)))
    assert run_interlocutions(db, pid) == 3
    r = {x.mention_id: x for x in db.query(Interlocution)}
    assert r[q2].reiteration_of == r[q1].id and r[q2].reiteration_same_topic is False
    assert r[q3].reiteration_of == r[q2].id and r[q3].reiteration_same_topic is True   # la più recente precedente
    assert r[q1].outcome == "negativo" and r[q1].outcome_mention_id == q3


# --- «stesso argomento» richiede un argomento presente e uguale in entrambe ---

def test_argomento_assente_in_entrambe_reiterazione_si_stesso_argomento_no():
    casi = [il(1, argomento=None), il(2, quando=T0 + G, argomento=None)]
    assert find_reiterations(casi) == {2: 1}
    assert find_reiterations(casi, same_topic=True) == {}


def test_argomento_assente_in_una_sola_reiterazione_si_stesso_argomento_no():
    casi = [il(1), il(2, quando=T0 + G, argomento=None)]
    assert find_reiterations(casi) == {2: 1}
    assert find_reiterations(casi, same_topic=True) == {}
    casi = [il(1, argomento=None), il(2, quando=T0 + G)]
    assert find_reiterations(casi) == {2: 1}
    assert find_reiterations(casi, same_topic=True) == {}


def test_argomento_presente_e_uguale_e_stesso_argomento():
    casi = [il(1, argomento="conti"), il(2, quando=T0 + G, argomento="conti")]
    assert find_reiterations(casi) == {2: 1}
    assert find_reiterations(casi, same_topic=True) == {2: 1}


def test_quella_senza_argomento_non_interrompe_la_ricerca_dello_stesso_argomento():
    # 1 conti, 2 senza argomento, 3 conti: 3 riapre 2 (la più recente) ed è sullo stesso argomento di 1
    casi = [il(1), il(2, quando=T0 + G, argomento=None), il(3, quando=T0 + 2 * G)]
    assert find_reiterations(casi) == {2: 1, 3: 2}
    assert find_reiterations(casi, same_topic=True) == {3: 1}


def test_catena_su_database_la_reiterazione_senza_argomento_non_chiude_in_negativo(db, db_org_id):
    from datetime import datetime, timezone
    from app.models import Interlocution, MentionEnrichment
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    U = timezone.utc
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    q1 = add(db, pid, ds, "@bancaxyz nessuno mi aiuta da giorni", author="anna", external_id="A1",
             at=datetime(2026, 5, 4, 9, tzinfo=U))                      # nessun ambito del Dizionario Tematico
    add(db, pid, ds, "@anna verifichiamo subito", author="bancaxyz", parent_external_id="A1",
        at=datetime(2026, 5, 4, 10, tzinfo=U))
    q2 = add(db, pid, ds, "@bancaxyz sono di nuovo qui in attesa", author="anna",
             at=datetime(2026, 5, 6, 9, tzinfo=U))                      # nessun ambito nemmeno qui
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("neutro", (), True)))
    assert run_interlocutions(db, pid) == 2
    argomenti = {e.mention_id: e.topic_primary for e in db.query(MentionEnrichment)}
    assert argomenti[q1] is None and argomenti[q2] is None
    r = {x.mention_id: x for x in db.query(Interlocution)}
    assert r[q2].reiteration_of == r[q1].id                    # resta nel conteggio generale
    assert r[q2].reiteration_same_topic is False               # ma non in quello «stesso argomento»
    assert r[q1].outcome == "non_determinato"                  # e non chiude in negativo la precedente
