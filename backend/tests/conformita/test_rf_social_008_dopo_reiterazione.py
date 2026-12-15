"""Esiti positivi dopo reiterazione: l'interlocuzione si chiude bene, ma l'utente ha dovuto riscrivere.

Conta le interlocuzioni con esito positivo che:
- hanno almeno una reiterazione successiva dello stesso utente verso lo stesso ente (di qualunque
  argomento) pubblicata prima del contenuto che dà l'esito, oppure
- sono esse stesse una reiterazione sullo stesso argomento di un'interlocuzione precedente (decisione
  Q15: l'utente ha dovuto riscrivere sullo stesso argomento e questa volta ha ottenuto la soluzione).
Una reiterazione su altro argomento non conta da sola. Ogni interlocuzione conta al più una volta.
Risultati attesi calcolati a mano (lunedì è il 4 maggio 2026)."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.reptech import analytics as ra
from app.reptech import indicators as ind
from tests.conformita import ricalcolo
from app.reptech.pairs import row_key
from tests.conformita.scenari import interloc, per_coppia, riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-008")
U = timezone.utc


def _g(giorno, ora=9):
    return datetime(2026, 5, giorno, ora, tzinfo=U)


LUNEDI = ("lunedi", "@bancaxyz conto bloccato KO", "anna", _g(4))
RISPOSTA_MARTEDI = ("risposta", "@anna verifichiamo subito", "bancaxyz", _g(5))
GRAZIE_MERCOLEDI = ("grazie", "@bancaxyz grazie, risolto", "anna", _g(6))


def _catena(db, db_org_id, post, argomenti=False):
    """Esegue i tre stadi sui post dati (chiave, testo, autore, quando): è un'interlocuzione ogni post
    che contiene «KO». Con `argomenti` si carica il Dizionario Tematico di prova («conto bloccato» →
    conti, «app» → app). Ritorna (progetto, id per chiave, interlocuzioni per id del post)."""
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    if argomenti:
        upload(db, pid, TEMATICO, kind="tematico")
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
    i = ra.social(righe, ra.fetch_interlocutions(db, pid, {row_key(r) for r in righe}))["interlocutions"]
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


def _tab(i, mention, quando, esito=None, esito_il=None, reiterazione_di=None, stesso_argomento=False, ente="xyz"):
    """Riga della tabella `interlocution`, una per coppia contenuto + ente (D3)."""
    return SimpleNamespace(id=i, mention_id=mention, entity_key=ente, opened_at=quando, outcome=esito, outcome_at=esito_il,
                           reiteration_of=reiterazione_di, reiteration_same_topic=stesso_argomento)


def test_regola_sulle_righe_della_tabella():
    lun, mer, ven = datetime(2026, 5, 4, 9), datetime(2026, 5, 6, 9), datetime(2026, 5, 8, 9)
    # 1: positivo venerdì con reiterazione mercoledì → conta; 2 (la reiterazione): positivo, nessuna dopo
    assert ra.positive_after_reiteration([_tab(1, 101, lun, "positivo", ven),
                                          _tab(2, 102, mer, "positivo", ven, reiterazione_di=1)]) == {(101, "xyz")}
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


def test_reiterazione_sullo_stesso_argomento_con_esito_positivo_conta(db, db_org_id):
    """Lunedì «conto bloccato», risposta lunedì sera; mercoledì l'utente riscrive sullo stesso argomento
    (la prima diventa negativa); giovedì nuova risposta, venerdì «grazie»: conta il mercoledì, che è
    una reiterazione sullo stesso argomento chiusa in positivo. Prima della decisione Q15: zero."""
    pid, ids, inter = _catena(db, db_org_id, [
        LUNEDI, ("risposta1", "@anna verifichiamo subito", "bancaxyz", _g(4, 18)),
        ("mercoledi", "@bancaxyz conto ancora bloccato KO", "anna", _g(6)),
        ("risposta2", "@anna ci scusi, verifichiamo di nuovo", "bancaxyz", _g(7)),
        ("grazie", "@bancaxyz grazie, risolto", "anna", _g(8))], argomenti=True)
    lun, mer = inter[ids["lunedi"]], inter[ids["mercoledi"]]
    assert (mer.reiteration_of, mer.reiteration_same_topic) == (lun.id, True)
    assert (lun.outcome, mer.outcome) == ("negativo", "positivo")
    assert ra.positive_after_reiteration(inter.values()) == {(ids["mercoledi"], "xyz")}
    righe = ra.fetch_rows(db, pid, ra.ReptechFilters(), ra.entity_meta(db, pid))
    i = ra.social(righe, ra.fetch_interlocutions(db, pid, {row_key(r) for r in righe}))["interlocutions"]
    assert (i["resolved_all"], i["resolved_after_reiteration"]) == (1, 1)
    r = _righe_del_file(db, pid)[ind.SYSTEM_KEY]
    assert (r["esito_positivo"], r["esito_positivo_dopo_reiterazione"]) == (1, 1)
    assert ricalcolo.social(db, pid, "2026-05")["esito_positivo_dopo_reiterazione"] == 1
    tab = ricalcolo.tabella_interlocuzioni(db, pid)                 # per (id del post, ente), D3
    assert ricalcolo.positivi_dopo_reiterazione(ricalcolo.valutazioni(db, pid), tab) == {(ids["mercoledi"], "xyz")}


def test_reiterazione_su_altro_argomento_con_esito_positivo_non_conta_da_sola(db, db_org_id):
    """Lunedì «conto bloccato», risposta lunedì sera; mercoledì l'utente scrive sull'app (altro
    argomento); giovedì risposta, venerdì «grazie». Il mercoledì è positivo ma non conta: è una
    reiterazione su altro argomento. Conta il lunedì (regola di prima: reiterazione prima dell'esito)."""
    pid, ids, inter = _catena(db, db_org_id, [
        LUNEDI, ("risposta1", "@anna verifichiamo subito", "bancaxyz", _g(4, 18)),
        ("mercoledi", "@bancaxyz app KO", "anna", _g(6)),
        ("risposta2", "@anna verifichiamo anche questo", "bancaxyz", _g(7)),
        ("grazie", "@bancaxyz grazie, risolto", "anna", _g(8))], argomenti=True)
    lun, mer = inter[ids["lunedi"]], inter[ids["mercoledi"]]
    assert (mer.reiteration_of, mer.reiteration_same_topic) == (lun.id, False)
    assert (lun.outcome, mer.outcome) == ("positivo", "positivo")
    assert ra.positive_after_reiteration(inter.values()) == {(ids["lunedi"], "xyz")}
    r = _righe_del_file(db, pid)[ind.SYSTEM_KEY]
    assert (r["esito_positivo"], r["esito_positivo_dopo_reiterazione"]) == (2, 1)
    tab = ricalcolo.tabella_interlocuzioni(db, pid)                 # per (id del post, ente), D3
    assert ricalcolo.positivi_dopo_reiterazione(ricalcolo.valutazioni(db, pid), tab) == {(ids["lunedi"], "xyz")}


def test_regola_reiterazione_sullo_stesso_argomento_sulle_righe_della_tabella():
    lun, mer, gio, ven = (datetime(2026, 5, d, 9) for d in (4, 6, 7, 8))
    # B riscrive A sullo stesso argomento e si chiude in positivo: conta B
    assert ra.positive_after_reiteration([_tab(1, 101, lun, "negativo", mer),
                                          _tab(2, 102, mer, "positivo", ven, 1, True)]) == {(102, "xyz")}
    # su altro argomento B non conta da sola
    assert ra.positive_after_reiteration([_tab(1, 101, lun, "negativo", mer),
                                          _tab(2, 102, mer, "positivo", ven, 1, False)]) == set()
    # catena: A positiva con esito PRIMA di B non conta (B arriva dopo l'esito); B conta una volta
    assert ra.positive_after_reiteration([_tab(1, 101, lun, "positivo", lun.replace(hour=18)),
                                          _tab(2, 102, mer, "positivo", ven, 1, True)]) == {(102, "xyz")}
    # catena: A positiva con esito DOPO B conta per la regola di prima; B per la sua; nessuna due volte
    tre = [_tab(1, 101, lun, "positivo", ven), _tab(2, 102, mer, "positivo", ven, 1, True),
           _tab(3, 103, gio, "positivo", ven, 2, True)]
    assert ra.positive_after_reiteration(tre) == {(101, "xyz"), (102, "xyz"), (103, "xyz")}
    # reiterazione sullo stesso argomento senza esito positivo: mai
    for esito in ("negativo", "in_privato", "non_determinato", None):
        assert ra.positive_after_reiteration([_tab(1, 101, lun),
                                              _tab(2, 102, mer, esito, ven if esito else None, 1, True)]) == set()


def test_indicatore_colonna_e_report():
    righe = [riga(n, interlocuzione=True) for n in (1, 2, 3, 4)]
    inter = per_coppia(
        interloc(1, risposta=11, minuti=60.0, esito="positivo", minuti_risoluzione=120.0, dopo_reiterazione=True),
        interloc(2, esito="positivo", dopo_reiterazione=True),          # senza risposta dell'ente: conta
        interloc(3, risposta=13, minuti=30.0, esito="positivo", minuti_risoluzione=90.0),
        interloc(4, risposta=14, minuti=30.0, esito="negativo"))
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
    assert dict(kv)[ETICHETTA_REPORT] == 2
    assert etichette.index(ETICHETTA_REPORT) == etichette.index("di cui con risposta dell'ente") + 1
    assert "stesso argomento" in dict(ind.SOCIAL_COLUMNS)["esito_positivo_dopo_reiterazione"]


ETICHETTA_REPORT = "di cui dopo che l'utente ha dovuto riscrivere (reiterazione prima dell'esito o sullo stesso argomento)"
