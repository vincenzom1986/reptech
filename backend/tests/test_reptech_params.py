"""Parametri del motore RepTech per progetto: predefiniti, validazione, API del Supervisore, registro."""
from datetime import datetime, timedelta, timezone

import pytest

from app.api.deps import AuthCtx, get_current_user
from app.main import app
from app.models import AuditEvent, ReptechParams, User
from app.reptech import params as rp
from tests.reptech_helpers import add, make_project, upload

U = timezone.utc
# valori di «tipo di account» che la fonte usa per gli account non privati (scritti qui a mano)
TIPI_NON_PRIVATI = ["business", "company", "organization", "brand", "media", "government", "azienda",
                    "organizzazione", "istituzione", "testata"]
PREDEFINITI = {"response_window_days": 7, "reiteration_window_days": 7, "resolution_window_days": 14,
               "non_private_author_types": TIPI_NON_PRIVATI}


def _as(role, org_id, uid=2):
    u = User(id=uid, org_id=org_id, email=f"{role}{uid}@t.io", password_hash="x", name=role.title(), role=role,
             email_verified=True)
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=u, org_id=org_id, role=role)


def _events(db, event):
    db.expire_all()
    return [e for e in db.query(AuditEvent).order_by(AuditEvent.id) if e.event == event]


# --- modulo ---------------------------------------------------------------------------------------

def test_progetto_senza_riga_usa_i_predefiniti(db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    assert rp.defaults() == PREDEFINITI
    assert rp.load(db, pid) == PREDEFINITI
    assert rp.applied(db, pid) == PREDEFINITI
    # mai ricalcolato: i parametri coincidono, ma le regole del motore non risultano applicate
    assert rp.pending_reasons(db, pid) == ["regole"]
    assert db.query(ReptechParams).count() == 0                       # leggere non crea la riga


def test_salvataggio_parziale_e_lettura(db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    prima, dopo = rp.save(db, pid, {"reiteration_window_days": 3}, "Anna")
    assert prima == PREDEFINITI
    assert dopo == {**PREDEFINITI, "reiteration_window_days": 3}
    assert rp.load(db, pid) == dopo
    riga = db.query(ReptechParams).one()
    assert (riga.project_id, riga.updated_by) == (pid, "Anna") and riga.updated_at is not None
    rp.save(db, pid, {"resolution_window_days": 2}, "Bruno")           # gli altri valori restano
    assert rp.load(db, pid) == {**PREDEFINITI, "reiteration_window_days": 3, "resolution_window_days": 2}
    assert db.query(ReptechParams).count() == 1
    altro, _ = make_project(db, db_org_id)
    assert rp.load(db, altro) == PREDEFINITI                          # per progetto


@pytest.mark.parametrize("valore", [0, 91, -1, 2.5, "abc", "", None, True, [7], "7 giorni"])
def test_valori_fuori_intervallo_o_non_interi_rifiutati(valore):
    with pytest.raises(rp.ParamError) as exc:
        rp.validate({"reiteration_window_days": valore})
    assert "tra 1 e 90" in str(exc.value) and "reiterazione" in str(exc.value)


def test_estremi_e_interi_scritti_come_testo_accettati():
    assert rp.validate({"response_window_days": 1, "reiteration_window_days": 90, "resolution_window_days": "14"}) == \
        {"response_window_days": 1, "reiteration_window_days": 90, "resolution_window_days": 14}
    assert rp.validate({"response_window_days": 3.0}) == {"response_window_days": 3}


def test_parametro_sconosciuto_rifiutato():
    with pytest.raises(rp.ParamError) as exc:
        rp.validate({"finestra_inventata": 3})
    assert "finestra_inventata" in str(exc.value)


def test_valore_salvato_non_valido_ricade_sul_predefinito(db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    db.add(ReptechParams(project_id=pid, params={"reiteration_window_days": 500, "response_window_days": 2,
                                                 "parametro_futuro": ["x"]}))
    db.commit()
    assert rp.load(db, pid) == {**PREDEFINITI, "response_window_days": 2}


def test_valori_applicati_dallultimo_ricalcolo(db, db_org_id):
    """I valori «in uso» sono quelli con cui la tabella delle interlocuzioni è stata ricostruita
    l'ultima volta: dopo un salvataggio restano quelli di prima finché non si ricalcola."""
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    pid, _ = make_project(db, db_org_id)
    rp.save(db, pid, {"reiteration_window_days": 3}, "Anna")
    assert rp.applied(db, pid) == PREDEFINITI and rp.pending(db, pid) is True
    run_entities(db, pid)                     # i due stadi del «Ricalcola»: entrambi annotano le regole
    run_interlocutions(db, pid)
    assert rp.applied(db, pid)["reiteration_window_days"] == 3 and rp.pending(db, pid) is False
    assert rp.load(db, pid)["reiteration_window_days"] == 3            # il ricalcolo non tocca i valori salvati
    assert db.query(ReptechParams).one().updated_by == "Anna"
    rp.save(db, pid, {"reiteration_window_days": 5}, "Anna")
    assert rp.applied(db, pid)["reiteration_window_days"] == 3 and rp.pending(db, pid) is True


def test_ricalcolo_senza_riga_la_crea_con_i_soli_valori_applicati(db, db_org_id):
    # prima il ricalcolo non creava la riga; ora deve annotare la versione delle regole applicata
    from app.reptech.interlocutions import run_interlocutions
    pid, _ = make_project(db, db_org_id)
    run_interlocutions(db, pid)
    row = db.query(ReptechParams).one()
    assert list(row.params) == [rp.APPLIED_KEY] and row.updated_by is None
    assert rp.applied(db, pid) == PREDEFINITI and rp.load(db, pid) == PREDEFINITI


# --- API ------------------------------------------------------------------------------------------

def test_api_lettura_scrittura_e_registro(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    base = f"/projects/{pid}/reptech/params"
    r = client.get(base).json()
    assert r["params"] == PREDEFINITI and r["defaults"] == PREDEFINITI and r["applied"] == PREDEFINITI
    # progetto mai ricalcolato: dati da ricalcolare per le regole del motore
    assert (r["updated_by"], r["updated_at"], r["editable"], r["pending_recalc"]) == (None, None, True, True)
    assert r["pending_reasons"] == [{"id": "regole", "label": "regole del motore aggiornate"}]
    assert r["limits"]["reiteration_window_days"] == {"min": 1, "max": 90}
    r = client.put(base, json={"reiteration_window_days": 3, "resolution_window_days": 2})
    assert r.status_code == 200
    atteso = {**PREDEFINITI, "reiteration_window_days": 3, "resolution_window_days": 2}
    assert r.json()["params"] == atteso and r.json()["updated_by"] == "Tester" and r.json()["updated_at"]
    assert r.json()["pending_recalc"] is True and r.json()["applied"] == PREDEFINITI
    assert client.get(base).json()["params"] == atteso
    ev = _events(db, "config.reptech_params")
    assert len(ev) == 1 and ev[0].outcome == "ok" and ev[0].user_id == 1
    assert ev[0].detail == {"project_id": pid, "params": atteso, "before": PREDEFINITI}


def test_api_valori_fuori_intervallo_rifiutati(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    base = f"/projects/{pid}/reptech/params"
    for bad in ({"reiteration_window_days": 0}, {"response_window_days": 91}, {"resolution_window_days": 2.5},
                {"reiteration_window_days": "tanti"}, {"reiteration_window_days": None},
                {"reiteration_window_days": 3, "response_window_days": 0}):
        r = client.put(base, json=bad)
        assert r.status_code == 422 and "tra 1 e 90" in r.json()["detail"], bad
    assert client.put(base, json={"finestra_inventata": 3}).status_code == 422
    assert client.put(base, json={}).status_code == 422
    assert client.get(base).json()["params"] == PREDEFINITI            # nulla salvato, nemmeno in parte
    assert db.query(ReptechParams).count() == 0 and _events(db, "config.reptech_params") == []


@pytest.mark.parametrize("valore", ["²", "³", "٣", "７", "1²", " ¹4 ", "+7", "-3", "7.0", "1_0"])
def test_cifre_non_ascii_o_segni_rifiutati_senza_errore_interno(valore):
    with pytest.raises(rp.ParamError):
        rp.validate({"response_window_days": valore})


def test_api_cifra_in_apice_risponde_422(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    for valore in ("²", "٣", "７"):
        r = client.put(f"/projects/{pid}/reptech/params", json={"response_window_days": valore})
        assert r.status_code == 422 and "tra 1 e 90" in r.json()["detail"], valore
    assert db.query(ReptechParams).count() == 0


def test_api_non_supervisore_non_scrive(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    base = f"/projects/{pid}/reptech/params"
    client.put(base, json={"reiteration_window_days": 3})
    _as("member", db_org_id)                                           # RepTech User: legge, non modifica
    got = client.get(base)
    assert got.status_code == 200 and got.json()["params"]["reiteration_window_days"] == 3
    assert got.json()["editable"] is False
    assert client.put(base, json={"reiteration_window_days": 5}).status_code == 403
    _as("admin", db_org_id, uid=3)                                     # RepTech Supervisor
    assert client.put(base, json={"reiteration_window_days": 5}).status_code == 200
    assert rp.load(db, pid)["reiteration_window_days"] == 5
    assert len(_events(db, "config.reptech_params")) == 2


def test_api_altra_organizzazione_e_progetto_non_reptech(client, db, db_org_id):
    from app.models import Organization
    pid, _ = make_project(db, db_org_id)
    altra = Organization(name="Altra")
    db.add(altra)
    db.commit()
    _as("owner", altra.id, uid=9)
    assert client.get(f"/projects/{pid}/reptech/params").status_code == 404
    assert client.put(f"/projects/{pid}/reptech/params", json={"reiteration_window_days": 3}).status_code == 404
    _as("owner", db_org_id, uid=1)
    lp, _ = make_project(db, db_org_id, kind="listening")
    assert client.get(f"/projects/{lp}/reptech/params").status_code == 409


def test_parametri_cancellati_con_il_progetto(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    client.put(f"/projects/{pid}/reptech/params", json={"reiteration_window_days": 3})
    assert client.delete(f"/projects/{pid}").status_code == 204
    db.expire_all()
    assert db.query(ReptechParams).count() == 0


# --- catena: i parametri salvati guidano il ricalcolo e sono riportati con i dati ---------------------

def test_ricalcola_usa_i_parametri_e_il_file_li_riporta(client, db, db_org_id):
    """anna scrive lunedì 4 e sabato 9 maggio (cinque giorni dopo). Con i predefiniti il sabato è una
    reiterazione; con la finestra a 3 giorni, dopo il ricalcolo, non lo è più."""
    import io

    from openpyxl import load_workbook

    from app.reptech import indicators as ind
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.conformita import ricalcolo

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    add(db, pid, ds, "@bancaxyz conto bloccato KO", author="anna", at=datetime(2026, 5, 4, 9, tzinfo=U))
    add(db, pid, ds, "@bancaxyz conto ancora bloccato KO", author="anna", at=datetime(2026, 5, 9, 9, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("negativo", (), True)))
    run_interlocutions(db, pid)

    def sistema():
        cols, righe, info = ind.build(db, pid, "social", "2026-05")
        return next(r for r in righe if r["ente"] == ind.SYSTEM_KEY), info, dict(cols)

    r, info, desc = sistema()
    assert (r["interlocuzioni"], r["reiterazioni"]) == (2, 1)
    assert (info["finestra_risposta_giorni"], info["finestra_reiterazione_giorni"], info["finestra_esito_giorni"]) == (7, 7, 14)
    assert "entro 7 giorni" in desc["reiterazioni"]
    assert ricalcolo.social(db, pid, "2026-05")["reiterazioni"] == 1

    assert client.put(f"/projects/{pid}/reptech/params", json={"reiteration_window_days": 3}).status_code == 200
    db.expire_all()
    r, info, _ = sistema()                         # salvato ma non ancora ricalcolato: i dati sono quelli di prima
    assert r["reiterazioni"] == 1 and info["finestra_reiterazione_giorni"] == 7
    assert "Ricalcola" in info["parametri_del_motore"]

    run_interlocutions(db, pid)
    r, info, desc = sistema()
    assert (r["interlocuzioni"], r["reiterazioni"]) == (2, 0)
    assert (info["finestra_risposta_giorni"], info["finestra_reiterazione_giorni"], info["finestra_esito_giorni"]) == (7, 3, 14)
    assert "entro 3 giorni" in desc["reiterazioni"] and "Ricalcola" not in info["parametri_del_motore"]
    assert ricalcolo.social(db, pid, "2026-05")["reiterazioni"] == 0   # il secondo calcolo legge la stessa tabella

    x = client.get(f"/projects/{pid}/reptech/interchange/indicators/social/2026-05")
    wb = load_workbook(io.BytesIO(x.content))
    inf = dict(wb["Informazioni"].iter_rows(values_only=True))
    assert (inf["finestra_risposta_giorni"], inf["finestra_reiterazione_giorni"], inf["finestra_esito_giorni"]) == (7, 3, 14)
    leg = dict(wb["Legenda"].iter_rows(values_only=True))
    assert "entro 3 giorni" in leg["reiterazioni"]
    # il flusso news non dipende dalle finestre: non le riporta
    _, _, info_news = ind.build(db, pid, "news", "2026-05")
    assert "finestra_reiterazione_giorni" not in info_news


def test_report_riporta_le_finestre_in_uso(db, db_org_id):
    from app.reptech import reports
    from app.reptech.interlocutions import run_interlocutions
    pid, _ = make_project(db, db_org_id)
    upload(db, pid)
    rp.save(db, pid, {"resolution_window_days": 2}, "Anna")
    run_interlocutions(db, pid)
    rep = reports.build(db, pid, "periodico", reports.ra.ReptechFilters())
    info = dict(rep.info)
    assert info["Finestre del motore (giorni)"] == "risposta 7, reiterazione 7, esito 2"


# --- parametro a lista: tipi di account che la fonte dichiara e che significano «non privato» ----------

def test_lista_dei_tipi_non_privati_predefinita_e_normalizzata(db, db_org_id):
    assert rp.defaults()["non_private_author_types"] == TIPI_NON_PRIVATI
    assert rp.limits()["non_private_author_types"] == {"type": "list", "max_items": 50, "max_length": 64}
    # senza maiuscole né spazi ai bordi, senza ripetizioni, nell'ordine dato
    assert rp.validate({"non_private_author_types": [" Business", "MEDIA ", "business", "ong"]}) == \
        {"non_private_author_types": ["business", "media", "ong"]}
    assert rp.validate({"non_private_author_types": []}) == {"non_private_author_types": []}   # lista vuota ammessa
    pid, _ = make_project(db, db_org_id)
    prima, dopo = rp.save(db, pid, {"non_private_author_types": ["Brand"]}, "Anna")
    assert prima == PREDEFINITI and dopo == {**PREDEFINITI, "non_private_author_types": ["brand"]}
    assert rp.load(db, pid)["reiteration_window_days"] == 7             # i tre interi restano come sono
    rp.save(db, pid, {"reiteration_window_days": 3}, "Anna")            # e viceversa
    assert rp.load(db, pid) == {**PREDEFINITI, "reiteration_window_days": 3, "non_private_author_types": ["brand"]}


@pytest.mark.parametrize("valore", ["business", None, 7, {"a": 1}, ["ok", 3], ["ok", None], ["ok", ""], ["ok", "   "],
                                    ["x" * 65], [str(i) for i in range(51)], True])
def test_lista_dei_tipi_non_privati_valori_rifiutati(valore):
    with pytest.raises(rp.ParamError) as exc:
        rp.validate({"non_private_author_types": valore})
    assert "Tipi di account non privati" in str(exc.value)


def test_lista_salvata_non_valida_ricade_sul_predefinito(db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    db.add(ReptechParams(project_id=pid, params={"non_private_author_types": "business", "response_window_days": 2}))
    db.commit()
    assert rp.load(db, pid) == {**PREDEFINITI, "response_window_days": 2}


def test_lista_applicata_dallarricchimento_degli_enti(db, db_org_id):
    """La lista è «in uso» da quando lo stadio che decide chi è privato l'ha letta; la ricostruzione
    delle interlocuzioni annota solo le sue finestre."""
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    pid, _ = make_project(db, db_org_id)
    rp.save(db, pid, {"non_private_author_types": ["brand"], "reiteration_window_days": 3}, "Anna")
    assert rp.pending(db, pid) is True
    run_interlocutions(db, pid)
    assert rp.applied(db, pid) == {**PREDEFINITI, "reiteration_window_days": 3} and rp.pending(db, pid) is True
    run_entities(db, pid)
    assert rp.applied(db, pid) == {**PREDEFINITI, "reiteration_window_days": 3, "non_private_author_types": ["brand"]}
    assert rp.pending(db, pid) is False
    run_interlocutions(db, pid)                                         # non cancella ciò che ha annotato l'altro stadio
    assert rp.applied(db, pid)["non_private_author_types"] == ["brand"]


def test_api_lista_dei_tipi_non_privati(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    base = f"/projects/{pid}/reptech/params"
    r = client.put(base, json={"non_private_author_types": ["Media", " ONG "]})
    assert r.status_code == 200 and r.json()["params"]["non_private_author_types"] == ["media", "ong"]
    assert r.json()["params"]["response_window_days"] == 7 and r.json()["pending_recalc"] is True
    bad = client.put(base, json={"non_private_author_types": "media"})
    assert bad.status_code == 422 and "Tipi di account non privati" in bad.json()["detail"]
    ev = _events(db, "config.reptech_params")
    assert len(ev) == 1 and ev[0].detail["params"]["non_private_author_types"] == ["media", "ong"]
    assert ev[0].detail["before"]["non_private_author_types"] == TIPI_NON_PRIVATI


# --- dati da ricalcolare: regole del motore, parametri, elenco degli account non privati ------------

REGOLE = {"id": "regole", "label": "regole del motore aggiornate"}
PARAMETRI = {"id": "parametri", "label": "parametri modificati"}
ELENCO = {"id": "elenco", "label": "elenco account non privati modificato"}


def _ricalcola(db, pid):
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    run_entities(db, pid)
    run_interlocutions(db, pid)


def _stato(client, pid):
    p = client.get(f"/projects/{pid}/reptech/params").json()
    a = client.get(f"/projects/{pid}/reptech/non-private-accounts").json()
    assert (p["pending_recalc"], p["pending_reasons"]) == (a["pending_recalc"], a["pending_reasons"])
    return p["pending_recalc"], [x["id"] for x in p["pending_reasons"]]


def test_progetto_mai_ricalcolato_dati_da_ricalcolare_per_le_regole(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    assert rp.pending_reasons(db, pid) == ["regole"] and rp.pending(db, pid) is True
    r = client.get(f"/projects/{pid}/reptech/params").json()
    assert (r["pending_recalc"], r["pending_reasons"]) == (True, [REGOLE])
    _ricalcola(db, pid)
    assert _stato(client, pid) == (False, [])
    v = db.query(ReptechParams).one().params[rp.APPLIED_KEY][rp.RULES_KEY]
    assert v == {"entities": rp.RULES_VERSION, "interlocutions": rp.RULES_VERSION}


def test_ricalcolo_parziale_o_con_regole_vecchie_resta_da_ricalcolare(db, db_org_id):
    from app.reptech.interlocutions import run_interlocutions
    pid, _ = make_project(db, db_org_id)
    run_interlocutions(db, pid)                       # manca lo stadio degli enti
    assert rp.pending_reasons(db, pid) == ["regole"]
    _ricalcola(db, pid)
    assert rp.pending_reasons(db, pid) == []
    # dati calcolati con le regole di prima (senza versione, o con un'altra versione)
    row = db.query(ReptechParams).one()
    for vecchie in ({}, {"entities": "0", "interlocutions": "0"}, {"entities": rp.RULES_VERSION}):
        row.params = {**row.params, rp.APPLIED_KEY: {**row.params[rp.APPLIED_KEY], rp.RULES_KEY: vecchie}}
        db.commit()
        assert rp.pending_reasons(db, pid) == ["regole"]


def test_aggiunta_e_rimozione_di_un_account_non_privato_dati_da_ricalcolare(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    _ricalcola(db, pid)
    assert _stato(client, pid) == (False, [])
    base = f"/projects/{pid}/reptech/non-private-accounts"
    voce = client.post(base, json={"channel": "Twitter", "handle": "corriere", "category": "testata"}).json()
    assert _stato(client, pid) == (True, ["elenco"])
    r = client.get(base).json()
    assert r["pending_reasons"] == [ELENCO]
    _ricalcola(db, pid)
    assert _stato(client, pid) == (False, [])
    assert client.delete(f"{base}/{voce['id']}").status_code == 204
    assert _stato(client, pid) == (True, ["elenco"])
    from app.reptech.enrich import run_entities
    run_entities(db, pid)                              # lo stadio degli enti applica l'elenco
    assert _stato(client, pid) == (False, [])


def test_import_csv_segnala_solo_se_aggiunge_almeno_una_riga(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    base = f"/projects/{pid}/reptech/non-private-accounts"
    client.post(base, json={"channel": "Twitter", "handle": "corriere", "category": "testata"})
    _ricalcola(db, pid)

    def importa(testo):
        return client.post(f"{base}/import", files={"file": ("e.csv", testo.encode(), "text/csv")}).json()
    assert importa("fonte;account;categoria\nTwitter;@Corriere;testata\nTwitter;x;sbagliata\n")["added"] == 0
    assert _stato(client, pid) == (False, [])
    assert importa("fonte;account;categoria\nTwitter;tg;testata\n")["added"] == 1
    assert _stato(client, pid) == (True, ["elenco"])


def test_aggiunta_senza_riga_dei_parametri_la_crea_senza_valori_salvati(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    _ricalcola(db, pid)
    client.post(f"/projects/{pid}/reptech/non-private-accounts",
                json={"channel": "Twitter", "handle": "corriere", "category": "testata"})
    r = client.get(f"/projects/{pid}/reptech/params").json()
    assert r["params"] == PREDEFINITI and r["updated_by"] is None


def test_piu_motivi_insieme_nellordine_regole_parametri_elenco(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    client.put(f"/projects/{pid}/reptech/params", json={"reiteration_window_days": 3})
    client.post(f"/projects/{pid}/reptech/non-private-accounts",
                json={"channel": "Twitter", "handle": "corriere", "category": "testata"})
    assert _stato(client, pid) == (True, ["regole", "parametri", "elenco"])
    _ricalcola(db, pid)
    assert _stato(client, pid) == (False, [])


def test_file_e_report_dicono_dati_da_ricalcolare_con_il_motivo(db, db_org_id):
    from app.reptech import indicators as ind
    from app.reptech import reports
    pid, _ = make_project(db, db_org_id)
    upload(db, pid)
    _, _, info = ind.build(db, pid, "social", "2026-05")
    assert info["stato_dei_dati"] == "dati da ricalcolare (regole del motore aggiornate): serve «Ricalcola»"
    assert dict(reports.build(db, pid, "periodico", reports.ra.ReptechFilters()).info)["Stato dei dati"] == \
        "dati da ricalcolare (regole del motore aggiornate): serve «Ricalcola»"
    _ricalcola(db, pid)
    _, _, info = ind.build(db, pid, "social", "2026-05")
    assert info["stato_dei_dati"] == "aggiornati all'ultimo ricalcolo"
    assert dict(reports.build(db, pid, "periodico", reports.ra.ReptechFilters()).info)["Stato dei dati"] == \
        "aggiornati all'ultimo ricalcolo"
    rp.save(db, pid, {"resolution_window_days": 2}, "Anna")
    _, _, info = ind.build(db, pid, "social", "2026-05")
    assert info["stato_dei_dati"] == "dati da ricalcolare (parametri modificati): serve «Ricalcola»"


def test_secondo_calcolo_legge_le_finestre_applicate(db, db_org_id):
    from tests.conformita import ricalcolo
    pid, _ = make_project(db, db_org_id)
    rp.save(db, pid, {"reiteration_window_days": 3}, "Anna")
    assert ricalcolo.finestre(db, pid)["reiteration_window_days"] == 7        # salvato, non applicato
    _ricalcola(db, pid)
    assert ricalcolo.finestre(db, pid)["reiteration_window_days"] == 3


# --- valutazioni per ente da fare (I23, D5) -------------------------------------------------------

def _due_enti_valutati(db, org_id, testi=("@bancaxyz ottima, @banca_abc non funziona",)):
    """Contenuti che nominano due enti, classificati; poi le coppie non principali tornano da
    valutare (come dopo la migrazione, D4)."""
    from app.models import MentionEntity
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.pairs import EVAL_FIELDS
    from tests.reptech_helpers import ENTI
    pid, ds = make_project(db, org_id)
    upload(db, pid, ENTI)
    ids = [add(db, pid, ds, t) for t in testi]
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("neutro", (), False)))
    for c in db.query(MentionEntity).filter(MentionEntity.entity_key == "abc"):
        for f in EVAL_FIELDS:
            setattr(c, f, None)
    db.commit()
    return pid, ids


def _label(db, pid, key):
    return next((r["label"] for r in rp.pending_out(db, pid)["pending_reasons"] if r["id"] == key), None)


def test_una_valutazione_per_ente_da_fare(db, db_org_id):
    pid, _ = _due_enti_valutati(db, db_org_id)
    assert rp.pending_evaluations(db, pid) == 1
    assert rp.pending_reasons(db, pid)[-1] == "valutazioni"
    assert _label(db, pid, "valutazioni") == "1 valutazione per ente da fare"
    assert "1 valutazione per ente da fare" in rp.pending_text(db, pid)


def test_piu_valutazioni_per_ente_da_fare_in_coda_agli_altri_motivi(db, db_org_id):
    pid, _ = _due_enti_valutati(db, db_org_id, ("@bancaxyz ottima, @banca_abc non funziona",
                                                "@bancaxyz lenta, @banca_abc gentile"))
    assert rp.pending_evaluations(db, pid) == 2
    assert rp.pending_reasons(db, pid) == ["regole", "valutazioni"]
    assert _label(db, pid, "valutazioni") == "2 valutazioni per ente da fare"
    assert rp.pending_text(db, pid) == ("dati da ricalcolare (regole del motore aggiornate, "
                                        "2 valutazioni per ente da fare): serve «Ricalcola»")


def test_contenuto_mai_classificato_nessuna_valutazione_da_fare(db, db_org_id):
    from app.reptech.enrich import run_entities
    from tests.reptech_helpers import ENTI
    pid, ds = make_project(db, db_org_id)
    upload(db, pid, ENTI)
    add(db, pid, ds, "@bancaxyz ottima, @banca_abc non funziona")
    run_entities(db, pid)
    assert rp.pending_evaluations(db, pid) == 0
    assert "valutazioni" not in rp.pending_reasons(db, pid)


def test_contenuto_escluso_o_di_un_ente_non_conta(db, db_org_id):
    from app.models import MentionEnrichment
    pid, (m,) = _due_enti_valutati(db, db_org_id)
    e = db.get(MentionEnrichment, m)
    e.excluded_reason = "fuori perimetro"
    db.commit()
    assert rp.pending_evaluations(db, pid) == 0
    e.excluded_reason, e.author_role = None, "ente"
    db.commit()
    assert rp.pending_evaluations(db, pid) == 0


def test_dopo_la_classificazione_il_motivo_sparisce(db, db_org_id):
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    pid, _ = _due_enti_valutati(db, db_org_id)
    assert "valutazioni" in rp.pending_reasons(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("neutro", (), False)), backlog=True)
    assert rp.pending_evaluations(db, pid) == 0
    assert "valutazioni" not in rp.pending_reasons(db, pid)
    _ricalcola(db, pid)
    assert rp.pending_out(db, pid) == {"pending_recalc": False, "pending_reasons": []}


def _pipeline(db, pid, monkeypatch, **kw):
    """Pipeline completa con un classificatore di prova; ritorna i testi mandati al classificatore."""
    from app.reptech import pipeline
    from app.reptech.classifier import FakeReptechClassifier
    seen = []

    def label(it):
        seen.append(it.text_masked)
        return ("neutro", (), False)
    monkeypatch.setattr(pipeline, "CLASSIFIER_FACTORY", lambda: FakeReptechClassifier(label))
    pipeline.run_pipeline(db, pid, {}, **kw)
    return seen


def _coppie_da_valutare(db, pid):
    from app.models import MentionEntity
    return db.query(MentionEntity).filter(MentionEntity.project_id == pid,
                                          MentionEntity.classified_at.is_(None)).count()


def test_avvio_automatico_non_classifica_le_valutazioni_arretrate(db, db_org_id, monkeypatch):
    """D15: dopo un import (o un nuovo dizionario, o la conservazione) la pipeline classifica solo i
    contenuti nuovi, con tutte le loro coppie; le coppie arretrate dei contenuti già classificati
    restano da valutare finché l'utente non avvia «Ricalcola»."""
    pid, _ = _due_enti_valutati(db, db_org_id)
    from app.models import Dataset
    nuovo = add(db, pid, db.query(Dataset.id).filter(Dataset.project_id == pid).scalar(),
                "@bancaxyz lenta, @banca_abc gentile")
    assert rp.pending_evaluations(db, pid) == 1
    seen = _pipeline(db, pid, monkeypatch)
    assert len(seen) == 2                                # le due coppie del contenuto nuovo
    from app.models import MentionEntity
    assert db.query(MentionEntity).filter(MentionEntity.mention_id == nuovo,
                                          MentionEntity.classified_at.is_(None)).count() == 0
    assert rp.pending_evaluations(db, pid) == 1 == _coppie_da_valutare(db, pid)


def test_ricalcola_classifica_le_valutazioni_arretrate(db, db_org_id, monkeypatch):
    pid, _ = _due_enti_valutati(db, db_org_id)
    attese = rp.pending_evaluations(db, pid)
    seen = _pipeline(db, pid, monkeypatch, backlog=True)
    assert len(seen) == attese == 1                      # «Ricalcola» fa esattamente quelle contate
    assert rp.pending_evaluations(db, pid) == 0 == _coppie_da_valutare(db, pid)


def test_spam_e_duplicati_esclusi_dalle_valutazioni_arretrate(db, db_org_id, monkeypatch):
    """Coppie arretrate e conteggio dell'avviso escludono spam e duplicati degli utenti (le righe che
    gli indicatori non mostrerebbero mai); la classificazione ordinaria dei contenuti nuovi non cambia."""
    from app.models import Dataset, Mention, MentionEnrichment
    pid, (a, b, c) = _due_enti_valutati(db, db_org_id, ("@bancaxyz ottima, @banca_abc non funziona",
                                                        "@bancaxyz lenta, @banca_abc gentile",
                                                        "@bancaxyz chiusa, @banca_abc aperta"))
    assert rp.pending_evaluations(db, pid) == 3
    db.get(Mention, a).spam = True
    db.get(Mention, b).is_duplicate = True
    ds = db.query(Dataset.id).filter(Dataset.project_id == pid).scalar()
    nuovo = add(db, pid, ds, "@bancaxyz spam, @banca_abc spam", spam=True)
    db.commit()
    assert rp.pending_evaluations(db, pid) == 1
    seen = _pipeline(db, pid, monkeypatch, backlog=True)
    # la coppia arretrata di c e le due coppie del contenuto nuovo (spam: classificato come sempre)
    assert len(seen) == 3
    assert db.get(MentionEnrichment, nuovo).classified_at is not None
    assert rp.pending_evaluations(db, pid) == 0
    assert _coppie_da_valutare(db, pid) == 2                # quelle di a (spam) e b (duplicato)
