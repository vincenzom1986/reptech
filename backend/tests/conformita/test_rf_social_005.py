"""Tempi di risposta e di risoluzione ricavati dalle date dei contenuti."""
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-005")


def test_tempi_in_minuti_dalla_data_del_post(db, db_org_id):
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import add, make_project, upload

    U = timezone.utc
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    q = add(db, pid, ds, "@bancaxyz bonifico non arrivato", author="anna", external_id="A1",
            at=datetime(2026, 5, 4, 9, 0, tzinfo=U))
    add(db, pid, ds, "@anna verifichiamo", author="bancaxyz", parent_external_id="A1", external_id="R1",
        at=datetime(2026, 5, 4, 10, 30, tzinfo=U))
    add(db, pid, ds, "@bancaxyz grazie, risolto", author="anna", parent_external_id="R1",
        at=datetime(2026, 5, 5, 9, 0, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "bonifico" in it.text_masked else ("positivo", (), False)))
    run_interlocutions(db, pid)
    r = db.query(Interlocution).filter_by(mention_id=q).one()
    assert r.opened_at.replace(tzinfo=None) == datetime(2026, 5, 4, 9, 0)
    assert r.response_at.replace(tzinfo=None) == datetime(2026, 5, 4, 10, 30)
    assert r.response_minutes == 90.0
    assert r.outcome == "positivo" and r.resolution_minutes == 1440.0      # dall'apertura all'esito


# --- tre tempi: prima risposta, intervento, risoluzione (dichiarata dall'ente / confermata dall'utente) ---
#
# Interlocuzione alle 9:00 del 4 maggio. I minuti si contano sempre da lì.
#   intervento            = primo post dell'ente collegato (la risposta o uno successivo) che invita in
#                           privato o dichiara la risoluzione;
#   risoluzione dell'ente = primo post dell'ente collegato che dichiara la risoluzione;
#   conferma dell'utente  = primo post successivo dello stesso utente, collegato, con segnale positivo.

APERTURA = datetime(2026, 5, 4, 9, 0, tzinfo=timezone.utc)


def _scambio(db, db_org_id, seguito):
    """Esegue i tre stadi su un'interlocuzione (id esterno A1) e sui contenuti dati:
    (chiave, testo, autore, quando, campi). Ritorna la riga dell'interlocuzione e gli id per chiave."""
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    ids = {"q": add(db, pid, ds, "@bancaxyz bonifico non arrivato", author="anna", external_id="A1", at=APERTURA)}
    for chiave, testo, autore, quando, campi in seguito:
        ids[chiave] = add(db, pid, ds, testo, author=autore, at=quando, **campi)
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "bonifico" in it.text_masked else ("positivo", (), False)))
    run_interlocutions(db, pid)
    return db.query(Interlocution).filter_by(mention_id=ids["q"]).one(), ids, pid


def _g(giorno, ora=10, minuti=0):
    return datetime(2026, 5, giorno, ora, minuti, tzinfo=timezone.utc)


CORTESIA = ("r", "@anna buongiorno, verifichiamo", "bancaxyz", _g(4), {"parent_external_id": "A1", "external_id": "R1"})
RISOLTO = ("ok", "@anna abbiamo risolto", "bancaxyz", _g(5), {})
GRAZIE = ("grazie", "@bancaxyz grazie", "anna", _g(6), {"parent_external_id": "R1"})


def _naive(dt):
    return dt.replace(tzinfo=None) if dt else None


def test_risposta_di_cortesia_poi_risolto_dellente_poi_grazie_dellutente(db, db_org_id):
    r, ids, _ = _scambio(db, db_org_id, [CORTESIA, RISOLTO, GRAZIE])
    assert r.response_minutes == 60.0                               # 10:00 del 4
    # la risposta di cortesia non è un intervento: lo è il post «abbiamo risolto» del giorno dopo
    assert r.intervention_mention_id == ids["ok"] and _naive(r.intervention_at) == datetime(2026, 5, 5, 10, 0)
    assert r.intervention_minutes == 1500.0                         # 25 ore
    assert r.entity_resolution_minutes == 1500.0                    # stesso post: dichiara la risoluzione
    assert r.user_confirmation_minutes == 2940.0                    # 49 ore
    # il tempo di risoluzione non cambia: è il primo dei due eventi positivi
    assert (r.outcome, r.outcome_mention_id, r.resolution_minutes) == ("positivo", ids["ok"], 1500.0)


def test_quattro_tempi_tutti_diversi_quando_lente_prima_invita_in_privato(db, db_org_id):
    invito = ("dm", "@anna ci scriva in DM", "bancaxyz", _g(4, 12), {})
    r, ids, _ = _scambio(db, db_org_id, [CORTESIA, invito, RISOLTO, GRAZIE])
    assert r.response_minutes == 60.0
    assert (r.intervention_mention_id, r.intervention_minutes) == (ids["dm"], 180.0)      # 12:00 del 4
    assert r.entity_resolution_minutes == 1500.0                    # l'invito in privato qui non conta
    assert r.user_confirmation_minutes == 2940.0
    assert r.resolution_minutes == 1500.0


def test_la_conferma_dellutente_puo_precedere_la_risoluzione_dichiarata_dallente(db, db_org_id):
    grazie = ("grazie", "@bancaxyz grazie", "anna", _g(5, 9), {"parent_external_id": "R1"})
    risolto = ("ok", "@anna abbiamo risolto", "bancaxyz", _g(6), {})
    r, ids, _ = _scambio(db, db_org_id, [CORTESIA, grazie, risolto])
    assert r.user_confirmation_minutes == 1440.0                    # 24 ore
    assert r.entity_resolution_minutes == 2940.0 and r.intervention_minutes == 2940.0
    # l'esito lo dà il primo evento positivo (l'utente); le due componenti ci sono entrambe
    assert (r.outcome_mention_id, r.resolution_minutes) == (ids["grazie"], 1440.0)


def test_risposta_che_invita_in_privato_e_gia_lintervento(db, db_org_id):
    r, ids, _ = _scambio(db, db_org_id, [
        ("r", "@anna ci scriva in DM", "bancaxyz", _g(4), {"parent_external_id": "A1"})])
    assert (r.intervention_mention_id, r.intervention_minutes) == (ids["r"], 60.0)
    assert _naive(r.intervention_at) == _naive(r.response_at) == datetime(2026, 5, 4, 10, 0)
    assert r.entity_resolution_minutes is None and r.user_confirmation_minutes is None
    assert (r.outcome, r.resolution_minutes) == ("in_privato", None)


def test_risposta_che_dichiara_la_risoluzione_e_intervento_e_risoluzione_dellente(db, db_org_id):
    r, ids, _ = _scambio(db, db_org_id, [
        ("r", "@anna abbiamo sistemato, ora funziona", "bancaxyz", _g(4), {"parent_external_id": "A1"})])
    assert (r.intervention_mention_id, r.intervention_minutes, r.entity_resolution_minutes) == (ids["r"], 60.0, 60.0)
    # decisione del committente: la risposta che dichiara la risoluzione dà l'esito positivo, e il
    # tempo di risoluzione è quello della risposta (prima: «non determinato», la risposta non contava)
    assert (r.outcome, r.outcome_mention_id, r.resolution_minutes) == ("positivo", ids["r"], 60.0)
    assert r.user_confirmation_minutes is None


def test_senza_segnali_i_tre_tempi_restano_vuoti(db, db_org_id):
    r, _, _ = _scambio(db, db_org_id, [
        CORTESIA, ("poi", "@anna la terremo aggiornata", "bancaxyz", _g(5), {})])
    assert r.response_minutes == 60.0
    assert (r.intervention_mention_id, r.intervention_at, r.intervention_minutes) == (None, None, None)
    assert r.entity_resolution_minutes is None and r.user_confirmation_minutes is None


def test_senza_risposta_i_tre_tempi_restano_vuoti_anche_con_esito(db, db_org_id):
    r, ids, _ = _scambio(db, db_org_id, [("grazie", "@bancaxyz grazie, risolto", "anna", _g(5), {})])
    assert r.response_mention_id is None
    assert (r.outcome, r.outcome_mention_id) == ("positivo", ids["grazie"])
    assert (r.intervention_mention_id, r.intervention_at, r.intervention_minutes) == (None, None, None)
    assert r.entity_resolution_minutes is None and r.user_confirmation_minutes is None
    assert r.resolution_minutes is None


def test_i_tre_tempi_valgono_anche_quando_lesito_e_negativo():
    from datetime import timedelta
    from app.reptech.interlocutions import detect_outcomes
    from tests.conformita.scenari import G, T0, ep, il, up
    risp = T0 + timedelta(hours=2)
    o = detect_outcomes([il(1, ext="E1")], {1: (10, "metadata")},
                        [ep(10, ext="R10"), ep(11, quando=risp + 2 * G, testo="@anna abbiamo risolto")],
                        [up(20, quando=risp + G, testo="ancora nulla"), up(21, quando=risp + 3 * G, testo="grazie")],
                        {})[1]
    assert (o["outcome"], o["mention_id"]) == ("negativo", 20)
    assert (o["intervention_id"], o["intervention_at"]) == (11, risp + 2 * G)
    assert o["entity_resolution_at"] == risp + 2 * G and o["user_confirmation_at"] == risp + 3 * G


def test_i_tre_tempi_si_cercano_nella_finestra_dellesito():
    from datetime import timedelta
    from app.reptech.interlocutions import detect_outcomes
    from tests.conformita.scenari import G, MIN, T0, ep, il, up
    risp = T0 + timedelta(hours=2)

    def caso(quando):
        return detect_outcomes([il(1, ext="E1")], {1: (10, "metadata")},
                               [ep(10, ext="R10"), ep(11, quando=quando, testo="@anna abbiamo risolto")],
                               [up(20, quando=quando, testo="grazie")], {})[1]
    dentro, fuori = caso(risp + 14 * G), caso(risp + 14 * G + MIN)
    assert (dentro["intervention_id"], dentro["entity_resolution_at"], dentro["user_confirmation_at"]) == \
        (11, risp + 14 * G, risp + 14 * G)
    assert (fuori["intervention_id"], fuori["intervention_at"], fuori["entity_resolution_at"],
            fuori["user_confirmation_at"]) == (None, None, None, None)


def test_un_post_dellente_non_collegato_non_e_un_intervento():
    from datetime import timedelta
    from app.reptech.interlocutions import detect_outcomes
    from tests.conformita.scenari import G, T0, ep, il
    risp = T0 + timedelta(hours=2)
    altri = [ep(11, quando=risp + G, testo="@bruno abbiamo risolto", cita=("bruno",)),       # altro utente
             ep(12, quando=risp + G, testo="@anna abbiamo risolto", canale="Facebook"),     # altra fonte
             ep(13, quando=risp + G, testo="@anna abbiamo risolto", ente="abc")]            # altro ente
    o = detect_outcomes([il(1, ext="E1")], {1: (10, "metadata")}, [ep(10, ext="R10")] + altri, [], {})[1]
    assert (o["intervention_id"], o["entity_resolution_at"]) == (None, None)


def test_medie_dei_tre_tempi_sulle_interlocuzioni_con_risposta_che_hanno_il_valore():
    from app.reptech import analytics as ra
    from app.reptech import indicators as ind
    from tests.conformita.scenari import interloc, per_coppia, riga
    righe = [riga(n, interlocuzione=True) for n in (1, 2, 3, 4)]
    inter = per_coppia(interloc(1, risposta=11, minuti=30.0, minuti_intervento=60.0, minuti_risoluzione_ente=100.0),
                       interloc(2, risposta=12, minuti=40.0, minuti_intervento=120.0, minuti_conferma_utente=300.0),
                       interloc(3, risposta=13, minuti=50.0),
                       interloc(4))
    i = ra.social(righe, inter)["interlocutions"]
    assert i["avg_intervention_minutes"] == 90.0                    # (60 + 120) / 2
    assert i["avg_entity_resolution_minutes"] == 100.0
    assert i["avg_user_confirmation_minutes"] == 300.0
    vuoto = ra.social([], {})["interlocutions"]
    assert (vuoto["avg_intervention_minutes"], vuoto["avg_entity_resolution_minutes"],
            vuoto["avg_user_confirmation_minutes"]) == (None, None, None)
    r = ind.social_row(righe, inter, "xyz", {}, {})
    assert (r["tempo_medio_intervento_min"], r["tempo_medio_risoluzione_ente_min"],
            r["tempo_medio_conferma_utente_min"]) == (90.0, 100.0, 300.0)


def test_le_tre_colonne_seguono_il_tempo_di_risoluzione_nel_file_degli_indicatori(db, db_org_id):
    from app.reptech import indicators as ind
    nomi = [k for k, _ in ind.SOCIAL_COLUMNS]
    n = nomi.index("tempo_medio_risoluzione_min")
    assert nomi[n + 1:n + 4] == ["tempo_medio_intervento_min", "tempo_medio_risoluzione_ente_min",
                                 "tempo_medio_conferma_utente_min"]
    invito = ("dm", "@anna ci scriva in DM", "bancaxyz", _g(4, 12), {})
    _, _, pid = _scambio(db, db_org_id, [CORTESIA, invito, RISOLTO, GRAZIE])
    _, righe, _ = ind.build(db, pid, "social", "2026-05")
    sistema = next(r for r in righe if r["ente"] == ind.SYSTEM_KEY)
    assert (sistema["tempo_medio_prima_risposta_tutte_min"], sistema["tempo_medio_risoluzione_min"]) == (60.0, 1500.0)
    assert (sistema["tempo_medio_intervento_min"], sistema["tempo_medio_risoluzione_ente_min"],
            sistema["tempo_medio_conferma_utente_min"]) == (180.0, 1500.0, 2940.0)
