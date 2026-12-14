"""Indicatori sulle interlocuzioni, a valle di etichette date. Risultati attesi calcolati a mano."""
import pytest

from app.reptech import analytics as ra
from app.reptech import indicators as ind
from tests.conformita.scenari import interloc, per_coppia, riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-015")


def _caso():
    righe = [
        riga(1, privato=True, interlocuzione=True, giudizio="negativo", score=-0.8, argomento="conti",
             like=4, repost=2, autore="anna"),
        riga(2, interlocuzione=True, giudizio="negativo", score=-0.4, argomento="conti", repost=1, autore="anna"),
        riga(3, menzione="implicit", privato=True, interlocuzione=True, giudizio="negativo", score=-0.6,
             argomento="truffe", like=2, autore="bruno"),
        riga(4, menzione="implicit", privato=True, giudizio="positivo", score=0.6, argomento="app",
             like=10, repost=3, autore="carla"),
        riga(5, ruolo="ente", padre="E1"),
        riga(6, ruolo="ente", e_repost=True),
    ]
    inter = per_coppia(interloc(1, risposta=5, minuti=90.0, esito="positivo", minuti_risoluzione=300.0),
                       interloc(2, reiterazione_di=101, stesso_argomento=True),
                       interloc(3, risposta=7, minuti=30.0, reiterazione_di=102, esito="negativo"))
    return righe, inter


def test_conteggi_delle_interlocuzioni():
    i = ra.social(*_caso())["interlocutions"]
    assert (i["total"], i["explicit"], i["implicit"]) == (3, 2, 1)
    assert (i["reiterations"], i["reiterations_pct"], i["reiterations_same_topic"]) == (2, 66.7, 1)
    assert i["avg_score"] == -0.6
    assert [t["topic"] for t in i["topics"]] == ["conti", "truffe"]


def test_risposte_ed_esiti():
    i = ra.social(*_caso())["interlocutions"]
    assert (i["explicit_answered"], i["explicit_answered_pct"]) == (1, 50.0)
    assert i["avg_first_response_minutes"] == 90.0
    assert (i["answered"], i["resolved"], i["resolved_pct"]) == (2, 1, 50.0)
    assert i["avg_resolution_minutes"] == 300.0


def test_post_dello_stesso_utente():
    a = ra.social(*_caso())["posts"]["authors"]
    assert (a["users"], a["multi_post_users"], a["avg_posts_per_user"]) == (3, 1, 1.33)


def test_file_degli_indicatori_ha_le_due_colonne():
    righe, inter = _caso()
    nomi = [c for c, _ in ind.SOCIAL_COLUMNS]
    assert nomi.index("reiterazioni_stesso_argomento") == nomi.index("reiterazioni") + 1
    r = ind.social_row(righe, inter, "xyz", {}, {})
    assert (r["reiterazioni"], r["reiterazioni_stesso_argomento"], r["reiterazioni_pct"]) == (2, 1, 66.7)
    assert set(nomi) == set(r)                                  # ogni colonna dichiarata ha un valore


# --- risposta e tempo di prima risposta su TUTTE le interlocuzioni (accanto a quelli sulle esplicite) ---

def _caso_risposte(ente="xyz", base=0):
    """Ente con 3 esplicite (2 con risposta: 60 e 180 minuti) e 4 implicite (2 con risposta: 30 e
    50 minuti; una delle due senza risposta non ha nemmeno la riga in tabella). In più un post che
    non è un'interlocuzione e un post dell'ente, che non devono contare."""
    b = base
    righe = [
        riga(b + 1, ente=ente, interlocuzione=True),
        riga(b + 2, ente=ente, interlocuzione=True),
        riga(b + 3, ente=ente, interlocuzione=True),
        riga(b + 4, ente=ente, menzione="implicit", interlocuzione=True),
        riga(b + 5, ente=ente, menzione="implicit", interlocuzione=True),
        riga(b + 6, ente=ente, menzione="implicit", interlocuzione=True),
        riga(b + 7, ente=ente, menzione="implicit", interlocuzione=True),
        riga(b + 8, ente=ente, menzione="implicit"),
        riga(b + 9, ente=ente, ruolo="ente", padre="E1"),
    ]
    inter = per_coppia(interloc(b + 1, risposta=b + 91, minuti=60.0, ente=ente),
                       interloc(b + 2, risposta=b + 92, minuti=180.0, ente=ente),
                       interloc(b + 3, ente=ente),
                       interloc(b + 4, risposta=b + 94, minuti=30.0, ente=ente),
                       interloc(b + 5, ente=ente),
                       interloc(b + 7, risposta=b + 97, minuti=50.0, ente=ente))
    return righe, inter


def _caso_due_enti():
    """`xyz` come sopra; `abc` con 1 esplicita con risposta (20 minuti) e 1 implicita senza."""
    righe, inter = _caso_risposte()
    righe += [riga(101, ente="abc", interlocuzione=True),
              riga(102, ente="abc", menzione="implicit", interlocuzione=True)]
    inter.update(per_coppia(interloc(101, risposta=191, minuti=20.0, ente="abc"), interloc(102, ente="abc")))
    return righe, inter


def test_risposta_su_tutte_le_interlocuzioni_diversa_da_quella_sulle_esplicite():
    i = ra.social(*_caso_risposte())["interlocutions"]
    assert (i["total"], i["explicit"], i["implicit"]) == (7, 3, 4)
    # sulle esplicite: 2 su 3; (60 + 180) / 2 — invariati
    assert (i["explicit_answered"], i["explicit_answered_pct"], i["avg_first_response_minutes"]) == (2, 66.7, 120.0)
    # su tutte: 4 su 7 = 57,1%; (60 + 180 + 30 + 50) / 4 = 80
    assert (i["answered"], i["answered_pct"]) == (4, 57.1)
    assert i["avg_first_response_minutes_all"] == 80.0


def test_risposta_su_tutte_senza_interlocuzioni_nessuna_divisione_per_zero():
    i = ra.social([], {})["interlocutions"]
    assert (i["explicit_answered_pct"], i["avg_first_response_minutes"]) == (None, None)
    assert (i["answered_pct"], i["avg_first_response_minutes_all"]) == (None, None)
    # post degli utenti presenti ma nessuna interlocuzione: stesso esito
    i = ra.social([riga(1), riga(2, menzione="implicit")], {})["interlocutions"]
    assert (i["answered_pct"], i["avg_first_response_minutes_all"]) == (None, None)


def test_risposta_su_tutte_con_interlocuzioni_ma_nessuna_risposta():
    righe = [riga(1, interlocuzione=True), riga(2, menzione="implicit", interlocuzione=True)]
    i = ra.social(righe, per_coppia(interloc(1), interloc(2)))["interlocutions"]
    assert (i["explicit_answered_pct"], i["avg_first_response_minutes"]) == (0.0, None)
    assert (i["answered_pct"], i["avg_first_response_minutes_all"]) == (0.0, None)


def test_solo_implicite_con_risposta_le_colonne_sulle_esplicite_restano_vuote():
    righe = [riga(1, menzione="implicit", interlocuzione=True), riga(2, menzione="implicit", interlocuzione=True)]
    i = ra.social(righe, per_coppia(interloc(1, risposta=9, minuti=45.0), interloc(2)))["interlocutions"]
    assert (i["explicit_answered_pct"], i["avg_first_response_minutes"]) == (None, None)
    assert (i["answered_pct"], i["avg_first_response_minutes_all"]) == (50.0, 45.0)


def test_file_degli_indicatori_ha_le_colonne_su_tutte_le_interlocuzioni():
    nomi = [c for c, _ in ind.SOCIAL_COLUMNS]
    desc = dict(ind.SOCIAL_COLUMNS)
    assert nomi.index("interlocuzioni_con_risposta_pct") == nomi.index("esplicite_con_risposta_pct") + 1
    assert nomi.index("tempo_medio_prima_risposta_tutte_min") == nomi.index("tempo_medio_prima_risposta_min") + 1
    assert len(nomi) == len(set(nomi))
    for c in ("interlocuzioni_con_risposta_pct", "tempo_medio_prima_risposta_tutte_min"):
        assert "tutte le interlocuzioni" in desc[c]
    for c in ("esplicite_con_risposta_pct", "tempo_medio_prima_risposta_min"):
        assert "esplicite" in desc[c]


def test_riga_dell_ente_nel_file_degli_indicatori():
    righe, inter = _caso_due_enti()
    r = ind.social_row([x for x in righe if x.target_entity == "xyz"], inter, "xyz", {}, {})
    assert (r["esplicite_con_risposta"], r["esplicite_con_risposta_pct"], r["tempo_medio_prima_risposta_min"]) == (2, 66.7, 120.0)
    assert (r["interlocuzioni_con_risposta"], r["interlocuzioni_con_risposta_pct"]) == (4, 57.1)
    assert r["tempo_medio_prima_risposta_tutte_min"] == 80.0
    r = ind.social_row([x for x in righe if x.target_entity == "abc"], inter, "abc", {}, {})
    assert (r["esplicite_con_risposta_pct"], r["tempo_medio_prima_risposta_min"]) == (100.0, 20.0)   # 1 su 1
    assert (r["interlocuzioni_con_risposta_pct"], r["tempo_medio_prima_risposta_tutte_min"]) == (50.0, 20.0)  # 1 su 2
    assert set(c for c, _ in ind.SOCIAL_COLUMNS) == set(r)


def test_riga_di_sistema_nel_file_degli_indicatori():
    righe, inter = _caso_due_enti()
    r = ind.social_row(righe, inter, ind.SYSTEM_KEY, {}, {})
    assert (r["interlocuzioni"], r["interlocuzioni_esplicite"], r["interlocuzioni_implicite"]) == (9, 4, 5)
    # sulle esplicite: 3 su 4 = 75%; (60 + 180 + 20) / 3 = 86,67
    assert (r["esplicite_con_risposta"], r["esplicite_con_risposta_pct"], r["tempo_medio_prima_risposta_min"]) == (3, 75.0, 86.67)
    # su tutte: 5 su 9 = 55,6%; (60 + 180 + 30 + 50 + 20) / 5 = 68
    assert (r["interlocuzioni_con_risposta"], r["interlocuzioni_con_risposta_pct"]) == (5, 55.6)
    assert r["tempo_medio_prima_risposta_tutte_min"] == 68.0


def test_report_riporta_le_due_misure_su_tutte_le_interlocuzioni():
    from app.reptech import reports
    kv = reports._social_kv(ra.social(*_caso_risposte()))
    etichette = [k for k, _ in kv]
    d = dict(kv)
    assert len(etichette) == len(d)
    assert d["Esplicite con risposta dell'ente (%)"] == 66.7
    assert d["Interlocuzioni con risposta dell'ente, su tutte le interlocuzioni (%)"] == 57.1
    assert d["Tempo medio di prima risposta, sulle esplicite (min)"] == 120
    assert d["Tempo medio di prima risposta, su tutte le interlocuzioni (min)"] == 80
    assert etichette.index("Interlocuzioni con risposta dell'ente, su tutte le interlocuzioni (%)") == \
        etichette.index("Esplicite con risposta dell'ente (%)") + 1
    assert etichette.index("Tempo medio di prima risposta, su tutte le interlocuzioni (min)") == \
        etichette.index("Tempo medio di prima risposta, sulle esplicite (min)") + 1


# --- esito su TUTTE le interlocuzioni, «di cui con risposta dell'ente» subito dopo ---

def _caso_esiti():
    """6 interlocuzioni di `xyz`: 3 con risposta (positivo in 120 minuti, negativo, non determinato)
    e 3 senza (positivo, negativo, nessun esito)."""
    righe = [riga(n, interlocuzione=True) for n in (1, 2, 3, 4, 5, 6)]
    inter = per_coppia(interloc(1, risposta=11, minuti=60.0, esito="positivo", minuti_risoluzione=120.0),
                       interloc(2, risposta=12, minuti=30.0, esito="negativo"),
                       interloc(3, risposta=13, minuti=90.0, esito="non_determinato"),
                       interloc(4, esito="positivo"),
                       interloc(5, esito="negativo"),
                       interloc(6))
    return righe, inter


def test_file_degli_indicatori_ha_le_colonne_di_esito_su_tutte_e_di_cui_con_risposta():
    nomi = [c for c, _ in ind.SOCIAL_COLUMNS]
    desc = dict(ind.SOCIAL_COLUMNS)
    assert nomi.index("esito_positivo_con_risposta") == nomi.index("esito_positivo") + 1
    assert nomi.index("esito_negativo_con_risposta") == nomi.index("esito_negativo") + 1
    assert len(nomi) == len(set(nomi))
    for c in ("esito_positivo", "esito_negativo"):
        assert "tutte le interlocuzioni" in desc[c]
    for c in ("esito_positivo_con_risposta", "esito_negativo_con_risposta"):
        assert desc[c] == "di cui con risposta dell'ente"
    assert "con risposta" in desc["esito_positivo_pct"] and "con risposta" in desc["tempo_medio_risoluzione_min"]


def test_riga_del_file_esiti_su_tutte_e_di_cui_con_risposta():
    r = ind.social_row(*_caso_esiti(), "xyz", {}, {})
    assert (r["interlocuzioni"], r["interlocuzioni_con_risposta"]) == (6, 3)
    assert (r["esito_positivo"], r["esito_positivo_con_risposta"]) == (2, 1)
    assert (r["esito_negativo"], r["esito_negativo_con_risposta"]) == (2, 1)
    # quota e tempo restano sulle sole interlocuzioni con risposta: 1 su 3; 120 minuti
    assert (r["esito_positivo_pct"], r["tempo_medio_risoluzione_min"]) == (33.3, 120.0)
    assert set(c for c, _ in ind.SOCIAL_COLUMNS) == set(r)


def test_report_riporta_lesito_positivo_su_tutte_e_di_cui_con_risposta():
    from app.reptech import reports
    kv = reports._social_kv(ra.social(*_caso_esiti()))
    etichette = [k for k, _ in kv]
    d = dict(kv)
    assert len(etichette) == len(d)
    assert d["Interlocuzioni con esito positivo, su tutte le interlocuzioni"] == 2
    assert d["di cui con risposta dell'ente"] == 1
    assert d["Esito positivo sulle interlocuzioni con risposta (%)"] == 33.3
    assert etichette.index("di cui con risposta dell'ente") == \
        etichette.index("Interlocuzioni con esito positivo, su tutte le interlocuzioni") + 1


# --- lo stesso utente è la coppia fonte + account ---

def _caso_due_fonti():
    """«anna» scrive due volte a `xyz` su Twitter (una con la fonte scritta diversamente) e una volta
    ad `abc` su Facebook; «bruno» una volta a `xyz` su Twitter. Gli utenti sono tre: anna di Twitter
    (2 post, 1 ente), anna di Facebook (1 post, 1 ente), bruno (1 post)."""
    return [riga(1, autore="anna", canale="Twitter"), riga(2, autore="anna", canale="Facebook", ente="abc"),
            riga(3, autore="anna", canale="twitter "), riga(4, autore="bruno", canale="Twitter")]


def test_stesso_nome_su_due_fonti_sono_due_utenti():
    a = ra.social(_caso_due_fonti(), {})["posts"]["authors"]
    assert (a["users"], a["multi_post_users"]) == (3, 1)
    assert a["multi_entity_users"] == 0                       # nessuno scrive a due enti dalla stessa fonte
    assert a["avg_posts_per_user"] == 1.33                    # 4 post / 3 utenti
    assert a["top"] == [{"author": "anna", "channel": "Twitter", "posts": 2, "entities": ["xyz"]},
                        {"author": "anna", "channel": "Facebook", "posts": 1, "entities": ["abc"]},
                        {"author": "bruno", "channel": "Twitter", "posts": 1, "entities": ["xyz"]}]


def test_stesso_account_sulla_stessa_fonte_verso_due_enti_e_un_utente_solo():
    righe = [riga(1, autore="anna"), riga(2, autore="anna", ente="abc"), riga(3, autore="anna", canale="Facebook")]
    a = ra.social(righe, {})["posts"]["authors"]
    assert (a["users"], a["multi_post_users"], a["multi_entity_users"]) == (2, 1, 1)


def test_file_degli_indicatori_conta_gli_utenti_per_fonte_e_account():
    r = ind.social_row(_caso_due_fonti(), {}, ind.SYSTEM_KEY, {}, {})
    assert (r["utenti_distinti"], r["utenti_con_piu_post"], r["utenti_verso_piu_enti"]) == (3, 1, 0)
    assert r["post_medi_per_utente"] == 1.33
