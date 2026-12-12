"""Esiti positivi dopo reiterazione: l'interlocuzione si chiude bene, ma l'utente ha dovuto riscrivere.

Conta le interlocuzioni con esito positivo che hanno almeno una reiterazione successiva dello stesso
utente verso lo stesso ente (di qualunque argomento) pubblicata prima del contenuto che dà l'esito.
Risultati attesi calcolati a mano (lunedì è il 4 maggio 2026)."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.reptech import analytics as ra
from app.reptech import indicators as ind
from tests.conformita import ricalcolo
from tests.conformita.scenari import interloc, riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-008")
U = timezone.utc


def _g(giorno, ora=9):
    return datetime(2026, 5, giorno, ora, tzinfo=U)


LUNEDI = ("lunedi", "@bancaxyz conto bloccato KO", "anna", _g(4))
RISPOSTA_MARTEDI = ("risposta", "@anna verifichiamo subito", "bancaxyz", _g(5))
GRAZIE_MERCOLEDI = ("grazie", "@bancaxyz grazie, risolto", "anna", _g(6))


def _catena(db, db_org_id, post):
    """Esegue i tre stadi sui post dati (chiave, testo, autore, quando): è un'interlocuzione ogni post
    che contiene «KO». Ritorna (progetto, id per chiave, interlocuzioni per id del post)."""
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    ids = {chiave: add(db, pid, ds, testo, author=autore, at=quando) for chiave, testo, autore, quando in post}
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("neutro", (), False)))
    run_interlocutions(db, pid)
    return pid, ids, {x.mention_id: x for x in db.query(Interlocution).filter_by(project_id=pid)}


def _righe_del_file(db, pid):
    _, righe, _ = ind.build(db, pid, "social", "2026-05")
    return {r["ente"]: r for r in righe}


def test_lunedi_mercoledi_risposta_giovedi_grazie_venerdi_il_lunedi_e_positivo_dopo_reiterazione(db, db_org_id):
    pid, ids, inter = _catena(db, db_org_id, [
        LUNEDI, ("mercoledi", "@bancaxyz conto ancora bloccato KO", "anna", _g(6)),
        ("risposta", "@anna verifichiamo subito", "bancaxyz", _g(7)),
        ("grazie", "@bancaxyz grazie, risolto", "anna", _g(8))])
    # la risposta di giovedì vale per entrambe; il «grazie» di venerdì le chiude entrambe in positivo
    assert inter[ids["mercoledi"]].reiteration_of == inter[ids["lunedi"]].id
    assert [inter[ids[k]].outcome for k in ("lunedi", "mercoledi")] == ["positivo", "positivo"]
    assert inter[ids["lunedi"]].outcome_mention_id == ids["grazie"]
    # solo il lunedì ha una reiterazione (mercoledì) prima dell'esito (venerdì); dopo il mercoledì nessuna
    righe = ra.fetch_rows(db, pid, ra.ReptechFilters(), ra.entity_meta(db, pid))
    i = ra.social(righe, ra.fetch_interlocutions(db, pid, {r.id for r in righe}))["interlocutions"]
    assert (i["resolved_all"], i["resolved_after_reiteration"]) == (2, 1)
    for chiave in ("xyz", ind.SYSTEM_KEY):
        r = _righe_del_file(db, pid)[chiave]
        assert (r["esito_positivo"], r["esito_positivo_con_risposta"], r["esito_positivo_dopo_reiterazione"]) == (2, 2, 1)
    assert ricalcolo.social(db, pid, "2026-05")["esito_positivo_dopo_reiterazione"] == 1
    assert _righe_del_file(db, pid)["abc"]["esito_positivo_dopo_reiterazione"] == 0


def test_esito_positivo_senza_reiterazioni_non_conta(db, db_org_id):
    pid, ids, inter = _catena(db, db_org_id, [LUNEDI, RISPOSTA_MARTEDI, GRAZIE_MERCOLEDI])
    assert inter[ids["lunedi"]].outcome == "positivo"
    r = _righe_del_file(db, pid)[ind.SYSTEM_KEY]
    assert (r["esito_positivo"], r["esito_positivo_dopo_reiterazione"]) == (1, 0)
    assert ricalcolo.social(db, pid, "2026-05")["esito_positivo_dopo_reiterazione"] == 0


def test_reiterazione_dopo_lesito_non_conta(db, db_org_id):
    pid, ids, inter = _catena(db, db_org_id, [
        LUNEDI, RISPOSTA_MARTEDI, GRAZIE_MERCOLEDI,
        ("venerdi", "@bancaxyz conto bloccato di nuovo KO", "anna", _g(8))])
    # venerdì l'utente riscrive (reiterazione del lunedì), ma l'esito positivo è di mercoledì
    assert inter[ids["venerdi"]].reiteration_of == inter[ids["lunedi"]].id
    assert (inter[ids["lunedi"]].outcome, inter[ids["lunedi"]].outcome_mention_id) == ("positivo", ids["grazie"])
    assert inter[ids["venerdi"]].outcome is None
    r = _righe_del_file(db, pid)[ind.SYSTEM_KEY]
    assert (r["interlocuzioni"], r["reiterazioni"]) == (2, 1)
    assert (r["esito_positivo"], r["esito_positivo_dopo_reiterazione"]) == (1, 0)
    assert ricalcolo.social(db, pid, "2026-05")["esito_positivo_dopo_reiterazione"] == 0


def test_la_reiterazione_di_un_altro_mese_conta_per_linterlocuzione_del_mese(db, db_org_id):
    """Interlocuzione il 30 aprile, reiterazione il 2 maggio, risposta il 3, «grazie» il 4: nel file
    di aprile c'è un esito positivo dopo reiterazione anche se la reiterazione è di maggio."""
    pid, ids, inter = _catena(db, db_org_id, [
        ("aprile", "@bancaxyz conto bloccato KO", "anna", datetime(2026, 4, 30, 9, tzinfo=U)),
        ("maggio", "@bancaxyz conto ancora bloccato KO", "anna", _g(2)),
        ("risposta", "@anna verifichiamo subito", "bancaxyz", _g(3)),
        ("grazie", "@bancaxyz grazie, risolto", "anna", _g(4))])
    _, righe, _ = ind.build(db, pid, "social", "2026-04")
    sistema = next(r for r in righe if r["ente"] == ind.SYSTEM_KEY)
    assert (sistema["interlocuzioni"], sistema["esito_positivo"], sistema["esito_positivo_dopo_reiterazione"]) == (1, 1, 1)
    assert ricalcolo.social(db, pid, "2026-04")["esito_positivo_dopo_reiterazione"] == 1
    assert _righe_del_file(db, pid)[ind.SYSTEM_KEY]["esito_positivo_dopo_reiterazione"] == 0     # maggio


def _tab(i, mention, quando, esito=None, esito_il=None, reiterazione_di=None):
    return SimpleNamespace(id=i, mention_id=mention, opened_at=quando, outcome=esito, outcome_at=esito_il,
                           reiteration_of=reiterazione_di)


def test_regola_sulle_righe_della_tabella():
    lun, mer, ven = datetime(2026, 5, 4, 9), datetime(2026, 5, 6, 9), datetime(2026, 5, 8, 9)
    # 1: positivo venerdì con reiterazione mercoledì → conta; 2 (la reiterazione): positivo, nessuna dopo
    assert ra.positive_after_reiteration([_tab(1, 101, lun, "positivo", ven),
                                          _tab(2, 102, mer, "positivo", ven, reiterazione_di=1)]) == {101}
    # esito negativo, in privato o assente: mai
    for esito in ("negativo", "in_privato", "non_determinato", None):
        assert ra.positive_after_reiteration([_tab(1, 101, lun, esito, ven if esito else None),
                                              _tab(2, 102, mer, reiterazione_di=1)]) == set()
    # reiterazione nello stesso istante dell'esito o dopo: non è «prima dell'esito»
    assert ra.positive_after_reiteration([_tab(1, 101, lun, "positivo", mer),
                                          _tab(2, 102, mer, reiterazione_di=1)]) == set()
    assert ra.positive_after_reiteration([_tab(1, 101, lun, "positivo", mer),
                                          _tab(2, 102, ven, reiterazione_di=1)]) == set()
    assert ra.positive_after_reiteration([]) == set()


def test_indicatore_colonna_e_report():
    righe = [riga(n, interlocuzione=True) for n in (1, 2, 3, 4)]
    inter = {1: interloc(1, risposta=11, minuti=60.0, esito="positivo", minuti_risoluzione=120.0, dopo_reiterazione=True),
             2: interloc(2, esito="positivo", dopo_reiterazione=True),          # senza risposta dell'ente: conta
             3: interloc(3, risposta=13, minuti=30.0, esito="positivo", minuti_risoluzione=90.0),
             4: interloc(4, risposta=14, minuti=30.0, esito="negativo")}
    i = ra.social(righe, inter)["interlocutions"]
    assert (i["resolved_all"], i["resolved"], i["resolved_after_reiteration"]) == (3, 2, 2)
    assert ra.outcome_stats(inter.values())["resolved_after_reiteration"] == 2
    assert ra.social([], {})["interlocutions"]["resolved_after_reiteration"] == 0
    r = ind.social_row(righe, inter, "xyz", {}, {})
    assert r["esito_positivo_dopo_reiterazione"] == 2
    nomi = [c for c, _ in ind.SOCIAL_COLUMNS]
    assert nomi.index("esito_positivo_dopo_reiterazione") == nomi.index("esito_positivo_con_risposta") + 1
    assert nomi.index("esito_positivo_pct") == nomi.index("esito_positivo_dopo_reiterazione") + 1
    assert "reiterazione" in dict(ind.SOCIAL_COLUMNS)["esito_positivo_dopo_reiterazione"]
    from app.reptech import reports
    kv = reports._social_kv(ra.social(righe, inter))
    etichette = [k for k, _ in kv]
    assert dict(kv)["di cui dopo almeno una reiterazione dell'utente"] == 2
    assert etichette.index("di cui dopo almeno una reiterazione dell'utente") == \
        etichette.index("di cui con risposta dell'ente") + 1
