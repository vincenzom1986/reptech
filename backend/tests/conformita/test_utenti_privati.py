"""Chi è «utente privato»: autore di un post che non è un ente, non è nell'elenco degli account non
privati del progetto (fonte + account) e che la fonte non dichiara come account non privato.

I totali non cambiano: cambiano solo le «separate evidenze» dei privati e le risposte dell'ente a
utenti privati. Valori attesi calcolati a mano sullo scenario di `_scenario` (maggio 2026).

Scenario (ente «xyz», account `bancaxyz`; tutti i post degli utenti citano @bancaxyz):
  autore     fonte     tipo dichiarato   like  repost   note
  anna       Twitter   —                    4       2   privata; l'ente le risponde
  corriere   Twitter   —                   10       5   in elenco come «testata»; l'ente le risponde
  negozio    Twitter   Business             6       1   dichiarato non privato dalla fonte
  corriere   Facebook  —                    2       0   stesso nome, altra fonte: privato
  marta      Twitter   personal             0       1   tipo dichiarato non in lista: privata
  tg         Twitter   media                8       3   in elenco come «istituzione» e dichiarato dalla fonte
Totali: 6 post, like 30, repost 12; post dell'ente 3 (uno generale, due risposte).
"""
from datetime import datetime, timedelta, timezone

import pytest

from app.models import MentionEnrichment
from app.reptech import enrich
from app.reptech import non_private as npa
from app.reptech import params as rp
from tests.reptech_helpers import add, make_project, upload

UTC = timezone.utc
T = datetime(2026, 5, 4, 9, tzinfo=UTC)
TIPI = frozenset({"business", "media"})


# --- regola pura -----------------------------------------------------------------------------------

def _stato(fonte="Twitter", account="anna", tipo=None, elenco=None, ruolo="utente", contenuto="post"):
    return enrich.private_status(contenuto, ruolo, fonte, account, tipo, elenco or {}, TIPI)


@pytest.mark.requisito("RF-SOCIAL-OBB-012")
def test_senza_elenco_e_senza_tipo_dichiarato_lautore_di_un_post_e_privato():
    assert _stato() == (True, None)


@pytest.mark.requisito("RF-SOCIAL-OBB-012")
def test_account_in_elenco_non_e_privato_e_il_motivo_riporta_la_categoria():
    elenco = {("twitter", "corriere"): "testata"}
    assert _stato(account="corriere", elenco=elenco) == (False, "elenco:testata")
    # confronto sulle forme normalizzate: maiuscole, spazi e @ non contano
    assert _stato(fonte=" TWITTER ", account="@Corriere", elenco=elenco) == (False, "elenco:testata")


@pytest.mark.requisito("RF-SOCIAL-OBB-012")
def test_stesso_nome_su_unaltra_fonte_resta_privato():
    elenco = {("twitter", "corriere"): "testata"}
    assert _stato(fonte="Facebook", account="corriere", elenco=elenco) == (True, None)


@pytest.mark.requisito("RF-SOCIAL-OBB-012")
def test_tipo_dichiarato_dalla_fonte_tra_i_valori_non_privati():
    assert _stato(tipo="business") == (False, "fonte:business")
    assert _stato(tipo="  Business ") == (False, "fonte:Business")      # senza maiuscole né spazi ai bordi
    assert _stato(tipo="personal") == (True, None)                      # valore non in lista
    assert _stato(tipo="") == (True, None) and _stato(tipo="   ") == (True, None)


@pytest.mark.requisito("RF-SOCIAL-OBB-012")
def test_lelenco_prevale_sulla_fonte_nel_motivo():
    elenco = {("twitter", "tg"): "istituzione"}
    assert _stato(account="tg", tipo="media", elenco=elenco) == (False, "elenco:istituzione")


@pytest.mark.requisito("RF-SOCIAL-OBB-012")
def test_enti_e_articoli_non_cambiano():
    elenco = {("twitter", "bancaxyz"): "azienda", ("news", "corriere"): "testata"}
    assert _stato(account="bancaxyz", ruolo="ente", elenco=elenco, tipo="business") == (False, None)
    assert _stato(fonte="News", account="corriere", contenuto="news", elenco=elenco) == (False, None)
    assert _stato(fonte="News", account="redazione", contenuto="news") == (False, None)


# --- su database -----------------------------------------------------------------------------------

def _scenario(db, org):
    pid, ds = make_project(db, org)
    upload(db, pid)
    ids = {
        "ente": add(db, pid, ds, "Da oggi il nuovo servizio di assistenza", author="bancaxyz", at=T),
        "anna": add(db, pid, ds, "@bancaxyz conto bloccato da ieri", author="anna", at=T, likes=4, shares=2,
                    external_id="A1"),
        "corriere": add(db, pid, ds, "@bancaxyz conto bloccato per molti clienti", author="Corriere", at=T,
                        likes=10, shares=5, external_id="C1"),
        "negozio": add(db, pid, ds, "@bancaxyz conto aziendale bloccato", author="negozio", at=T, likes=6,
                       shares=1, author_type="Business"),
        "corriere_fb": add(db, pid, ds, "@bancaxyz il conto non si apre", author="corriere", channel="Facebook",
                           at=T, likes=2, shares=0),
        "marta": add(db, pid, ds, "@bancaxyz conto fermo", author="marta", at=T, likes=0, shares=1,
                     author_type="personal"),
        "tg": add(db, pid, ds, "@bancaxyz conto bloccato: cosa succede?", author="tg", at=T, likes=8, shares=3,
                  author_type="media"),
        "risposta_anna": add(db, pid, ds, "@anna verifichiamo subito", author="bancaxyz",
                             at=T + timedelta(hours=1), parent_external_id="A1"),
        "risposta_corriere": add(db, pid, ds, "@corriere stiamo verificando", author="bancaxyz",
                                 at=T + timedelta(hours=2), parent_external_id="C1"),
        "articolo": add(db, pid, ds, "Banca XYZ S.p.A. apre una nuova filiale in centro città.", author="Notizie",
                        channel="News", at=T, title="Nuova filiale per Banca XYZ"),
    }
    return pid, ids


def _calcola(db, pid):
    from app.reptech import indicators
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.interlocutions import run_interlocutions
    enrich.run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("neutro", (), True)))
    run_interlocutions(db, pid)
    db.expire_all()
    _, righe, _ = indicators.build(db, pid, "social", "2026-05")
    return next(r for r in righe if r["ente"] == "xyz")


def _stati(db, ids):
    righe = {e.mention_id: e for e in db.query(MentionEnrichment)}
    return {nome: (righe[i].is_private_user, righe[i].non_private_reason) for nome, i in ids.items()}


TOTALI = {"post_utenti": 6, "post_espliciti": 6, "post_impliciti": 0, "like_totali": 30, "repost_totali": 12,
          "like_espliciti": 30, "repost_espliciti": 12, "interlocuzioni": 6, "interlocuzioni_con_risposta": 2,
          "post_ente": 3, "post_ente_verso_utenti": 2}


def _totali(r):
    return {k: r[k] for k in TOTALI}


@pytest.mark.requisito("RF-SOCIAL-OBB-012")
def test_ente_privato_account_in_elenco_e_dichiarato_dalla_fonte(db, db_org_id):
    pid, ids = _scenario(db, db_org_id)
    npa.add(db, pid, "Twitter", "@corriere", "testata", "quotidiano nazionale", "Supervisore")
    npa.add(db, pid, "twitter", "TG", "istituzione", None, "Supervisore")
    r = _calcola(db, pid)
    assert _stati(db, ids) == {
        "ente": (False, None), "anna": (True, None), "corriere": (False, "elenco:testata"),
        "negozio": (False, "fonte:Business"), "corriere_fb": (True, None), "marta": (True, None),
        "tg": (False, "elenco:istituzione"), "risposta_anna": (False, None), "risposta_corriere": (False, None),
        "articolo": (False, None)}
    assert _totali(r) == TOTALI
    assert (r["post_utenti_privati"], r["post_espliciti_privati"], r["post_impliciti_privati"]) == (3, 3, 0)
    ruoli = {e.mention_id: e.author_role for e in db.query(MentionEnrichment)}
    assert [ruoli[ids[k]] for k in ("ente", "corriere", "negozio", "tg")] == ["ente", "utente", "utente", "utente"]


@pytest.mark.requisito("RF-SOCIAL-OBB-013")
def test_repost_e_like_dei_privati_si_riducono_i_totali_no(db, db_org_id):
    pid, _ = _scenario(db, db_org_id)
    prima = _calcola(db, pid)                 # elenco vuoto: non privati solo «negozio» e «tg» (dichiarati dalla fonte)
    assert _totali(prima) == TOTALI
    # privati: anna 4/2, corriere 10/5, corriere su Facebook 2/0, marta 0/1 → like 16, repost 8
    assert (prima["like_espliciti_privati"], prima["repost_espliciti_privati"]) == (16, 8)
    assert (prima["like_medi_privati"], prima["repost_medi_privati"]) == (4.0, 2.0)        # 16/4 e 8/4
    npa.add(db, pid, "Twitter", "corriere", "testata", None, "Supervisore")
    npa.add(db, pid, "Twitter", "tg", "istituzione", None, "Supervisore")
    dopo = _calcola(db, pid)
    assert _totali(dopo) == TOTALI
    # privati: anna 4/2, corriere su Facebook 2/0, marta 0/1 → like 6, repost 3
    assert (dopo["like_espliciti_privati"], dopo["repost_espliciti_privati"]) == (6, 3)
    assert (dopo["like_medi_privati"], dopo["repost_medi_privati"]) == (2.0, 1.0)          # 6/3 e 3/3
    assert (dopo["like_totali"], dopo["like_medi"], dopo["repost_medi"]) == (30, 5.0, 2.0)  # 30/6 e 12/6


@pytest.mark.requisito("RF-SOCIAL-OBB-014")
def test_la_risposta_dellente_a_un_account_in_elenco_non_conta_tra_le_risposte_a_privati(db, db_org_id):
    pid, _ = _scenario(db, db_org_id)
    prima = _calcola(db, pid)
    assert (prima["post_ente"], prima["post_ente_verso_utenti"], prima["post_ente_risposte_privati"]) == (3, 2, 2)
    npa.add(db, pid, "Twitter", "corriere", "testata", None, "Supervisore")
    dopo = _calcola(db, pid)
    assert (dopo["post_ente"], dopo["post_ente_verso_utenti"], dopo["post_ente_risposte_privati"]) == (3, 2, 1)


@pytest.mark.requisito("RF-SOCIAL-OBB-012")
def test_tolta_la_voce_dallelenco_e_rieseguito_lautore_torna_privato(db, db_org_id):
    pid, ids = _scenario(db, db_org_id)
    voce = npa.add(db, pid, "Twitter", "corriere", "testata", None, "Supervisore")
    r = _calcola(db, pid)
    assert _stati(db, ids)["corriere"] == (False, "elenco:testata")
    assert (r["post_utenti_privati"], r["post_ente_risposte_privati"]) == (3, 1)   # anna, corriere su Facebook, marta
    assert npa.remove(db, pid, voce.id) is not None
    r = _calcola(db, pid)
    assert _stati(db, ids)["corriere"] == (True, None)
    assert (r["post_utenti"], r["post_utenti_privati"], r["post_ente_risposte_privati"]) == (6, 4, 2)   # + corriere
    assert _calcola(db, pid) == r                                                   # rieseguire non cambia nulla


@pytest.mark.requisito("RF-SOCIAL-OBB-012")
def test_i_valori_non_privati_sono_un_parametro_del_progetto(db, db_org_id):
    """Predefinito: «business» e «media» sono non privati, «personal» no. Se il Supervisore riduce la
    lista a «personal», dopo il ricalcolo si invertono."""
    pid, ids = _scenario(db, db_org_id)
    r = _calcola(db, pid)
    assert (r["post_utenti_privati"], _stati(db, ids)["tg"]) == (4, (False, "fonte:media"))   # tutti tranne negozio e tg
    rp.save(db, pid, {"non_private_author_types": [" Personal "]}, "Supervisore")
    r = _calcola(db, pid)
    s = _stati(db, ids)
    assert (s["negozio"], s["tg"], s["marta"]) == ((True, None), (True, None), (False, "fonte:personal"))
    assert (r["post_utenti"], r["post_utenti_privati"]) == (6, 5)
    rp.save(db, pid, {"non_private_author_types": []}, "Supervisore")                 # lista vuota: la fonte non conta
    assert _calcola(db, pid)["post_utenti_privati"] == 6


@pytest.mark.requisito("RF-SOCIAL-OBB-012")
def test_senza_dizionario_enti_vale_la_stessa_regola(db, db_org_id):
    pid, ds = make_project(db, db_org_id)
    a = add(db, pid, ds, "conto bloccato", author="anna", at=T)
    c = add(db, pid, ds, "conto bloccato", author="corriere", at=T)
    npa.add(db, pid, "Twitter", "corriere", "testata", None, "Supervisore")
    enrich.run_entities(db, pid)
    righe = {e.mention_id: (e.is_private_user, e.non_private_reason) for e in db.query(MentionEnrichment)}
    assert righe == {a: (True, None), c: (False, "elenco:testata")}
