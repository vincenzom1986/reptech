"""Flussi di anagrafica utenti e ruoli forniti dalla Banca (RNF-INT-OBB-004/005)."""
import json

import pytest

from app.models import AuditEvent, DirectoryImport, Session as DbSession, User
from app.service import config as service_config
from app.service import directory
from app.service.directory import FileRejected


def _csv(*rows, head="email;nome;cognome;codice_fiscale"):
    return ("\n".join([head, *rows]) + "\n").encode()


def _users(db, org):
    return {u.email: u for u in db.query(User).filter(User.org_id == org, User.source == "bank")}


def _run(db, org, kind, content, **kw):
    db.expire_all()
    return directory.run(db, org, kind, content, filename=f"{kind}.csv", **kw)


USERS = _csv("Anna.Rossi@banca.it;Anna;Rossi;RSSNNA", "bruno.verdi@banca.it;Bruno;Verdi;VRDBRN", "carla.neri@banca.it;Carla;Neri;NRECRL")


def test_users_file_creates_updates_and_deactivates(db, db_org_id):
    r = _run(db, db_org_id, "users", USERS)
    assert r["outcome"] == "ok" and r["counts"]["created"] == 3
    u = _users(db, db_org_id)
    anna = u["anna.rossi@banca.it"]                      # e-mail in minuscolo: è la chiave dell'utente federato
    assert anna.name == "Anna Rossi" and anna.attributes == {"codice_fiscale": "RSSNNA"}
    assert anna.role == "none" and anna.active and anna.password_hash == directory.NO_PASSWORD

    r = _run(db, db_org_id, "users", _csv("anna.rossi@banca.it;Anna;Rossi;RSSNNA99", "bruno.verdi@banca.it;Bruno;Verdi;VRDBRN"))
    assert r["counts"] == {"created": 0, "updated": 1, "reactivated": 0, "deactivated": 1, "unchanged": 1, "rows": 2, "errors": 0}
    u = _users(db, db_org_id)
    assert u["anna.rossi@banca.it"].attributes == {"codice_fiscale": "RSSNNA99"}
    assert u["carla.neri@banca.it"].active is False     # non cancellata

    r = _run(db, db_org_id, "users", USERS)
    assert r["counts"]["reactivated"] == 1 and _users(db, db_org_id)["carla.neri@banca.it"].active is True
    assert db.query(DirectoryImport).count() == 3
    assert db.query(AuditEvent).filter(AuditEvent.event == "directory.import").count() == 3


def test_bad_rows_are_skipped_and_reported(db, db_org_id):
    r = _run(db, db_org_id, "users", _csv("anna.rossi@banca.it;Anna;Rossi;X", "non-una-mail;B;V;Y", "ANNA.ROSSI@banca.it;Anna;Bis;Z"))
    assert r["outcome"] == "partial" and r["counts"]["created"] == 1 and r["counts"]["errors"] == 2
    assert [e["row"] for e in r["errors"]] == [2, 3] and "ripetuta" in r["errors"][1]["error"]


@pytest.mark.parametrize("content,needle", [
    (b"", "vuoto"),
    (b"nome;cognome\nAnna;Rossi\n", "campi obbligatori"),
    (b"email;nome\n", "non contiene righe"),
    (b"\xff\xfe\x00bad", "codifica"),
    (_csv("non-valida;A;B;C"), "Nessuna riga valida"),
])
def test_unreadable_file_is_rejected_and_nothing_changes(db, db_org_id, content, needle):
    _run(db, db_org_id, "users", USERS)
    r = _run(db, db_org_id, "users", content)
    assert r["outcome"] == "rejected" and needle in r["errors"][0]["error"]
    assert all(u.active for u in _users(db, db_org_id).values()) and len(_users(db, db_org_id)) == 3


def test_truncated_file_is_rejected(db, db_org_id):
    _run(db, db_org_id, "users", USERS)
    r = _run(db, db_org_id, "users", _csv("anna.rossi@banca.it;Anna;Rossi;RSSNNA"))     # toglierebbe 2 utenti su 3
    assert r["outcome"] == "rejected" and "incompleto" in r["errors"][0]["error"]
    assert sum(u.active for u in _users(db, db_org_id).values()) == 3


def test_local_accounts_are_never_touched(db, db_org_id):
    db.add(User(org_id=db_org_id, email="admin@fornitore.it", password_hash="h", name="Admin", role="owner", email_verified=True))
    db.commit()
    r = _run(db, db_org_id, "users", _csv("admin@fornitore.it;Altro;Nome;X", "anna.rossi@banca.it;Anna;Rossi;Y"))
    assert r["outcome"] == "partial" and "utenza locale" in r["errors"][0]["error"]
    db.expire_all()
    admin = db.query(User).filter(User.email == "admin@fornitore.it").one()
    assert (admin.name, admin.role, admin.source, admin.active) == ("Admin", "owner", "local", True)
    _run(db, db_org_id, "roles", b"email;ruolo\nadmin@fornitore.it;REPTECH_USER\nanna.rossi@banca.it;REPTECH_USER\n")
    db.expire_all()
    assert db.query(User).filter(User.email == "admin@fornitore.it").one().role == "owner"


ROLES = b"email;ruolo\nanna.rossi@banca.it;REPTECH_USER\nanna.rossi@banca.it;REPTECH_SUPERVISOR\nbruno.verdi@banca.it;reptech_user\n"


def test_roles_file_assigns_and_removes(db, db_org_id):
    _run(db, db_org_id, "users", USERS)
    r = _run(db, db_org_id, "roles", ROLES)
    assert r["outcome"] == "ok" and r["counts"]["assigned"] == 2 and r["counts"]["unchanged"] == 1
    u = _users(db, db_org_id)
    assert (u["anna.rossi@banca.it"].role, u["bruno.verdi@banca.it"].role, u["carla.neri@banca.it"].role) == ("admin", "member", "none")

    from datetime import datetime, timedelta, timezone
    db.add(DbSession(user_id=u["bruno.verdi@banca.it"].id, token_hash="t1", expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
    db.commit()
    r = _run(db, db_org_id, "roles", b"email;ruolo\nanna.rossi@banca.it;REPTECH_USER\ncarla.neri@banca.it;REPTECH_USER\n")
    assert r["counts"]["removed"] == 1 and r["counts"]["changed"] == 1 and r["counts"]["assigned"] == 1
    u = _users(db, db_org_id)
    assert (u["anna.rossi@banca.it"].role, u["bruno.verdi@banca.it"].role, u["carla.neri@banca.it"].role) == ("member", "none", "member")
    assert db.query(DbSession).count() == 0             # ruolo tolto: sessione chiusa


def test_roles_semantic_checks(db, db_org_id):
    _run(db, db_org_id, "users", USERS)
    r = _run(db, db_org_id, "roles", b"email;ruolo\nanna.rossi@banca.it;REPTECH_USER\nignoto@banca.it;REPTECH_USER\nbruno.verdi@banca.it;CAPO\n")
    assert r["outcome"] == "partial" and r["counts"]["assigned"] == 1
    assert ["anagrafica" in r["errors"][0]["error"], "sconosciuto" in r["errors"][1]["error"]] == [True, True]
    assert _run(db, db_org_id, "roles", b"email\nanna.rossi@banca.it\n")["outcome"] == "rejected"


def test_roles_file_that_removes_everyone_is_rejected(db, db_org_id):
    _run(db, db_org_id, "users", USERS)
    _run(db, db_org_id, "roles", ROLES)
    r = _run(db, db_org_id, "roles", b"email;ruolo\ncarla.neri@banca.it;REPTECH_USER\n")
    assert r["outcome"] == "rejected"
    assert _users(db, db_org_id)["anna.rossi@banca.it"].role == "admin"


def test_dry_run_changes_nothing(db, db_org_id):
    r = _run(db, db_org_id, "users", USERS, dry_run=True)
    assert r["counts"]["created"] == 3 and r["dry_run"] is True
    assert _users(db, db_org_id) == {} and db.query(DirectoryImport).count() == 0


def test_json_and_xml_formats_with_configured_fields(db, db_org_id):
    service_config.save(db, db_org_id, {"directory": {"users": {"format": "json", "email_field": "mail", "name_fields": ["nominativo"], "records": "items"}}}, "t")
    r = _run(db, db_org_id, "users", json.dumps({"items": [{"mail": "a@banca.it", "nominativo": "A Uno", "sede": "Roma"}]}).encode())
    assert r["outcome"] == "ok" and _users(db, db_org_id)["a@banca.it"].attributes == {"sede": "Roma"}
    service_config.save(db, db_org_id, {"directory": {"users": {"format": "xml", "email_field": "mail", "name_fields": ["nome"], "record": "u"}}}, "t")
    xml = b'<?xml version="1.0"?><utenti><u><mail>a@banca.it</mail><nome>A Due</nome></u><u mail="b@banca.it"><nome>B</nome></u></utenti>'
    r = _run(db, db_org_id, "users", xml)
    assert r["outcome"] == "ok" and r["counts"]["created"] == 1 and r["counts"]["updated"] == 1
    assert directory.parse(b'[{"mail": "x@y.it"}]', {"format": "json"}) == [{"mail": "x@y.it"}]
    with pytest.raises(FileRejected):
        directory.parse(b'<!DOCTYPE x [<!ENTITY a "b">]><utenti/>', {"format": "xml", "record": "u"})
    with pytest.raises(FileRejected):
        directory.parse(b"{rotto", {"format": "json"})


def test_upload_api_and_outcome_log(client, db):
    r = client.post("/service/directory/users?dry_run=true", files={"file": ("utenti.csv", USERS, "text/csv")})
    assert r.status_code == 200 and r.json()["counts"]["created"] == 3
    assert client.get("/service/directory/imports").json() == []
    r = client.post("/service/directory/users", files={"file": ("utenti.csv", USERS, "text/csv")})
    assert r.json()["outcome"] == "ok"
    client.post("/service/directory/roles", files={"file": ("ruoli.csv", ROLES, "text/csv")})
    log = client.get("/service/directory/imports").json()
    assert [(x["kind"], x["outcome"], x["filename"], x["origin"]) for x in log] == [
        ("roles", "ok", "ruoli.csv", "upload"), ("users", "ok", "utenti.csv", "upload")]
    members = {m["email"]: m for m in client.get("/orgs/members").json()}
    anna = members["anna.rossi@banca.it"]
    assert anna["source"] == "bank" and anna["role"] == "admin"
    # RNF-ID-OBB-004: il ruolo di un utente della Banca non si cambia a mano
    assert client.patch(f"/orgs/members/{anna['id']}", json={"role": "member"}).status_code == 400
    assert client.post("/service/directory/altro", files={"file": ("x.csv", b"a", "text/csv")}).status_code == 422
