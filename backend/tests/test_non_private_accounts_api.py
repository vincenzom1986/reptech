"""Account non privati del progetto: API del Supervisore (elenco, aggiunta, rimozione, CSV), ruoli,
registro delle attività, lettore del contenuto."""
from datetime import datetime, timezone

import pytest

from app.api.deps import AuthCtx, get_current_user
from app.main import app
from app.models import AuditEvent, NonPrivateAccount, User
from app.reptech import non_private as npa
from tests.reptech_helpers import add, make_project, upload

U = timezone.utc


def _as(role, org_id, uid=2):
    u = User(id=uid, org_id=org_id, email=f"{role}{uid}@t.io", password_hash="x", name=role.title(), role=role,
             email_verified=True)
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=u, org_id=org_id, role=role)


def _events(db, event="config.non_private_accounts"):
    db.expire_all()
    return [e for e in db.query(AuditEvent).order_by(AuditEvent.id) if e.event == event]


def _base(pid):
    return f"/projects/{pid}/reptech/non-private-accounts"


# --- API ------------------------------------------------------------------------------------------

def test_api_elenco_aggiunta_rimozione_e_registro(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    r = client.get(_base(pid)).json()
    assert r["items"] == [] and r["editable"] is True
    assert [c["id"] for c in r["categories"]] == ["testata", "azienda", "istituzione", "associazione", "altro"]
    assert r["categories"][0]["label"] == "Testata o giornalista"
    r = client.post(_base(pid), json={"channel": "Twitter", "handle": "@Corriere", "category": "testata",
                                      "note": "quotidiano"})
    assert r.status_code == 201
    voce = r.json()
    assert (voce["channel"], voce["handle"], voce["category"], voce["category_label"], voce["note"]) == \
        ("Twitter", "@Corriere", "testata", "Testata o giornalista", "quotidiano")
    assert voce["created_by"] == "Tester" and voce["created_at"]
    client.post(_base(pid), json={"channel": "Facebook", "handle": "comune", "category": "istituzione"})
    elenco = client.get(_base(pid)).json()["items"]
    assert [(v["channel"], v["handle"], v["note"]) for v in elenco] == [("Facebook", "comune", None),
                                                                        ("Twitter", "@Corriere", "quotidiano")]
    assert client.delete(f"{_base(pid)}/{voce['id']}").status_code == 204
    assert [v["handle"] for v in client.get(_base(pid)).json()["items"]] == ["comune"]
    assert client.delete(f"{_base(pid)}/{voce['id']}").status_code == 404          # già tolta
    ev = _events(db)
    assert [e.detail["action"] for e in ev] == ["add", "add", "remove"] and all(e.outcome == "ok" for e in ev)
    assert ev[0].user_id == 1
    assert ev[0].detail == {"project_id": pid, "action": "add", "channel": "Twitter", "handle": "@Corriere",
                            "category": "testata"}
    assert ev[2].detail == {"project_id": pid, "action": "remove", "channel": "Twitter", "handle": "@Corriere",
                            "category": "testata"}


def test_api_categoria_obbligatoria_e_validata_e_doppione(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    for corpo in ({"channel": "Twitter", "handle": "corriere"},
                  {"channel": "Twitter", "handle": "corriere", "category": ""},
                  {"channel": "Twitter", "handle": "corriere", "category": "giornale"},
                  {"channel": "Twitter", "handle": "corriere", "category": "Testata"}):
        r = client.post(_base(pid), json=corpo)
        assert r.status_code == 422 and "categoria" in r.json()["detail"].lower(), corpo
    assert client.post(_base(pid), json={"channel": "", "handle": "corriere", "category": "testata"}).status_code == 422
    assert client.post(_base(pid), json={"channel": "Twitter", "handle": "@", "category": "testata"}).status_code == 422
    assert db.query(NonPrivateAccount).count() == 0 and _events(db) == []
    assert client.post(_base(pid), json={"channel": "Twitter", "handle": "corriere", "category": "testata"}).status_code == 201
    r = client.post(_base(pid), json={"channel": "twitter", "handle": "@Corriere", "category": "azienda"})
    assert r.status_code == 409 and "già" in r.json()["detail"]
    assert db.query(NonPrivateAccount).count() == 1 and len(_events(db)) == 1


def test_api_chi_non_e_supervisore_legge_ma_non_scrive(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    voce = client.post(_base(pid), json={"channel": "Twitter", "handle": "corriere", "category": "testata"}).json()
    _as("member", db_org_id)                                           # RepTech User
    got = client.get(_base(pid))
    assert got.status_code == 200 and got.json()["editable"] is False and len(got.json()["items"]) == 1
    assert client.post(_base(pid), json={"channel": "Twitter", "handle": "tg", "category": "testata"}).status_code == 403
    assert client.delete(f"{_base(pid)}/{voce['id']}").status_code == 403
    assert client.post(f"{_base(pid)}/import",
                       files={"file": ("a.csv", b"fonte,account,categoria,nota\nTwitter,tg,testata,\n", "text/csv")}).status_code == 403
    assert db.query(NonPrivateAccount).count() == 1 and len(_events(db)) == 1
    _as("admin", db_org_id, uid=3)                                     # RepTech Supervisor
    assert client.post(_base(pid), json={"channel": "Twitter", "handle": "tg", "category": "testata"}).status_code == 201
    assert client.delete(f"{_base(pid)}/{voce['id']}").status_code == 204
    assert [e.user_id for e in _events(db)] == [1, 3, 3]


def test_api_altra_organizzazione_e_progetto_non_reptech(client, db, db_org_id):
    from app.models import Organization
    pid, _ = make_project(db, db_org_id)
    voce = client.post(_base(pid), json={"channel": "Twitter", "handle": "corriere", "category": "testata"}).json()
    altro, _ = make_project(db, db_org_id)
    assert client.delete(f"{_base(altro)}/{voce['id']}").status_code == 404        # voce di un altro progetto
    altra = Organization(name="Altra")
    db.add(altra)
    db.commit()
    _as("owner", altra.id, uid=9)
    assert client.get(_base(pid)).status_code == 404
    assert client.post(_base(pid), json={"channel": "Twitter", "handle": "tg", "category": "testata"}).status_code == 404
    assert client.delete(f"{_base(pid)}/{voce['id']}").status_code == 404
    _as("owner", db_org_id, uid=1)
    lp, _ = make_project(db, db_org_id, kind="listening")
    assert client.get(_base(lp)).status_code == 409
    assert db.query(NonPrivateAccount).count() == 1


def test_elenco_cancellato_con_il_progetto(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    client.post(_base(pid), json={"channel": "Twitter", "handle": "corriere", "category": "testata"})
    assert client.delete(f"/projects/{pid}").status_code == 204
    db.expire_all()
    assert db.query(NonPrivateAccount).count() == 0


# --- CSV ------------------------------------------------------------------------------------------

CSV = ("fonte;account;categoria;nota\n"                       # riga 1: intestazione
       "Twitter;@Corriere;testata;quotidiano nazionale\n"      # 2 valida
       "Facebook;Comune di Esempio;Istituzione;\n"             # 3 valida (categoria senza maiuscole)
       "Twitter;negozio;negozio;\n"                            # 4 categoria non ammessa
       ";tg;testata;\n"                                        # 5 fonte mancante
       "Twitter;;azienda;\n"                                   # 6 account mancante
       "twitter;CORRIERE;azienda;di nuovo\n"                   # 7 doppione della riga 2
       "Twitter;gia_presente;altro;\n"                         # 8 doppione di una voce già in elenco
       "\n"                                                    # 9 riga vuota: ignorata
       "Instagram;ong_esempio;associazione;nota con ; no\n")   # 10 troppi campi


def _importa(client, pid, testo, nome="elenco.csv"):
    dati = testo if isinstance(testo, bytes) else testo.encode("utf-8")
    return client.post(f"{_base(pid)}/import", files={"file": (nome, dati, "text/csv")})


def test_csv_righe_valide_non_valide_e_doppioni(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    client.post(_base(pid), json={"channel": "Twitter", "handle": "gia_presente", "category": "altro"})
    r = _importa(client, pid, CSV)
    assert r.status_code == 200
    esito = r.json()
    assert (esito["added"], esito["duplicates"]) == (2, 2)
    assert [x["line"] for x in esito["invalid"]] == [4, 5, 6, 10]
    testi = {x["line"]: x["error"].lower() for x in esito["invalid"]}
    assert "categoria" in testi[4] and "fonte" in testi[5] and "account" in testi[6] and "colonne" in testi[10]
    voci = {(v.channel_key, v.handle_key): (v.category, v.note, v.created_by) for v in db.query(NonPrivateAccount)}
    assert voci == {("twitter", "gia_presente"): ("altro", None, "Tester"),
                    ("twitter", "corriere"): ("testata", "quotidiano nazionale", "Tester"),
                    ("facebook", "comune di esempio"): ("istituzione", None, "Tester")}
    assert len(esito["items"]) == 3                                    # l'elenco aggiornato torna con il riepilogo
    ev = _events(db)
    assert ev[-1].detail == {"project_id": pid, "action": "import", "file": "elenco.csv", "added": 2,
                             "duplicates": 2, "invalid": 4}
    again = _importa(client, pid, CSV).json()                           # ricaricare lo stesso file non aggiunge nulla
    assert (again["added"], again["duplicates"], len(again["invalid"])) == (0, 4, 4)
    assert db.query(NonPrivateAccount).count() == 3


def test_csv_con_virgole_bom_e_colonne_in_altro_ordine(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    testo = "﻿Categoria,Account,Fonte\nazienda,negozio_esempio,Twitter\n"   # senza la colonna nota
    esito = _importa(client, pid, testo).json()
    assert (esito["added"], esito["duplicates"], esito["invalid"]) == (1, 0, [])
    v = db.query(NonPrivateAccount).one()
    assert (v.channel, v.handle, v.category, v.note) == ("Twitter", "negozio_esempio", "azienda", None)


def test_csv_senza_le_colonne_richieste_o_vuoto_rifiutato(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    r = _importa(client, pid, "canale,utente\nTwitter,tg\n")
    assert r.status_code == 422 and "fonte, account, categoria" in r.json()["detail"]
    assert _importa(client, pid, "").status_code == 422
    assert _importa(client, pid, b"\xff\xfe\x00\x01" * 10).status_code == 422
    assert db.query(NonPrivateAccount).count() == 0 and _events(db) == []


# --- dati non validi: 422, mai un errore interno né un valore salvato come testo ---------------------

@pytest.mark.parametrize("voce", [
    {"channel": "Twitter", "handle": "corriere", "category": ["testata"]},
    {"channel": "Twitter", "handle": "corriere", "category": {"id": "testata"}},
    {"channel": ["Twitter"], "handle": "corriere", "category": "testata"},
    {"channel": {"x": 1}, "handle": "corriere", "category": "testata"},
    {"channel": "Twitter", "handle": ["corriere"], "category": "testata"},
    {"channel": "Twitter", "handle": {"h": "corriere"}, "category": "testata"},
    {"channel": "Twitter", "handle": 12345, "category": "testata"},
    {"channel": "Twitter", "handle": "corriere", "category": "testata", "note": ["nota"]},
    {"channel": "Twitter", "handle": "corr\x00iere", "category": "testata"},
    {"channel": "Twit\nter", "handle": "corriere", "category": "testata"},
])
def test_api_campi_non_testuali_o_con_caratteri_di_controllo_422(client, db, db_org_id, voce):
    pid, _ = make_project(db, db_org_id)
    r = client.post(_base(pid), json=voce)
    assert r.status_code == 422, r.text
    assert db.query(NonPrivateAccount).count() == 0 and _events(db) == []


def test_api_lunghezze_massime(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    assert client.post(_base(pid), json={"channel": "T" * (npa.MAX_CHANNEL + 1), "handle": "corriere",
                                         "category": "testata"}).status_code == 422
    assert client.post(_base(pid), json={"channel": "Twitter", "handle": "c" * (npa.MAX_HANDLE + 1),
                                         "category": "testata"}).status_code == 422
    assert client.post(_base(pid), json={"channel": "T" * npa.MAX_CHANNEL, "handle": "c" * npa.MAX_HANDLE,
                                         "category": "testata", "note": "n" * npa.MAX_NOTE}).status_code == 201


def test_csv_con_un_campo_oltre_il_limite_del_modulo_csv_rifiutato_per_intero(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    testo = "fonte;account;categoria;nota\nTwitter;corriere;testata;\nTwitter;tg;testata;" + "x" * 140_000 + "\n"
    r = _importa(client, pid, testo)
    assert r.status_code == 422 and "campo" in r.json()["detail"].lower()
    assert db.query(NonPrivateAccount).count() == 0 and _events(db) == []


def test_csv_caratteri_di_controllo_e_lunghezze_rendono_la_riga_non_valida(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    righe = ["fonte;account;categoria;nota",                              # 1
             "Twitter;cor\x00riere;testata;",                              # 2 NUL nell'account
             "Twit\x07ter;tg;testata;",                                    # 3 carattere di controllo nella fonte
             "Twitter;" + "a" * (npa.MAX_HANDLE + 1) + ";testata;",        # 4 account troppo lungo
             "T" * (npa.MAX_CHANNEL + 1) + ";tg;testata;",                 # 5 fonte troppo lunga
             "Twitter;tg;testata;" + "n" * (npa.MAX_NOTE + 1),             # 6 nota troppo lunga
             "Twitter;tg_nota;testata;nota\x00 con NUL",                   # 7 NUL nella nota (PostgreSQL non lo accetta)
             "Twitter;tg;testata;nota normale"]                            # 8 valida
    esito = _importa(client, pid, "\n".join(righe) + "\n").json()
    assert [x["line"] for x in esito["invalid"]] == [2, 3, 4, 5, 6, 7]
    testi = {x["line"]: x["error"].lower() for x in esito["invalid"]}
    assert "account" in testi[2] and "fonte" in testi[3] and "account" in testi[4] and "fonte" in testi[5]
    assert "nota" in testi[6] and "nota" in testi[7]
    assert esito["added"] == 1


# --- lettore del contenuto ---------------------------------------------------------------------------

def test_il_lettore_dice_se_lautore_e_privato_e_perche(client, db, db_org_id):
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    quando = datetime(2026, 5, 4, 9, tzinfo=U)
    add(db, pid, ds, "@bancaxyz conto bloccato", author="anna", at=quando)
    add(db, pid, ds, "@bancaxyz conto bloccato a molti", author="corriere", at=quando)
    add(db, pid, ds, "@bancaxyz conto aziendale bloccato", author="negozio", at=quando, author_type="Business")
    add(db, pid, ds, "Nuovo servizio", author="bancaxyz", at=quando)
    add(db, pid, ds, "Banca XYZ S.p.A. apre una nuova filiale in centro.", author="Notizie", channel="News", at=quando,
        title="Nuova filiale per Banca XYZ")
    npa.add(db, pid, "Twitter", "corriere", "testata", None, "Anna")
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("neutro", (), False)))
    righe = client.get(f"/projects/{pid}/reptech/mentions", params={"kind": "all"}).json()
    stato = {r["author"]: (r["author_role"], r["is_private_user"], r["non_private_reason"]) for r in righe}
    assert stato == {"anna": ("utente", True, None), "corriere": ("utente", False, "elenco:testata"),
                     "negozio": ("utente", False, "fonte:Business"),
                     # per enti e articoli la distinzione non si applica
                     "bancaxyz": ("ente", None, None), "Notizie": ("utente", None, None)}
