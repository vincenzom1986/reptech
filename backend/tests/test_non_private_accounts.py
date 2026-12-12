"""Elenco degli account non privati del progetto: archivio e riconoscimento del «tipo di account»
dichiarato dalla fonte al caricamento dei dati."""
import pytest

from app.models import NonPrivateAccount
from app.reptech import non_private as npa
from tests.reptech_helpers import make_project


# --- archivio -------------------------------------------------------------------------------------

def test_aggiunta_con_forme_normalizzate_e_indice(db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    v = npa.add(db, pid, " Twitter ", "@Corriere", "testata", "  quotidiano  ", "Anna")
    assert (v.channel, v.channel_key, v.handle, v.handle_key) == ("Twitter", "twitter", "@Corriere", "corriere")
    assert (v.category, v.note, v.created_by) == ("testata", "quotidiano", "Anna") and v.created_at is not None
    assert npa.index(db, pid) == {("twitter", "corriere"): "testata"}
    altro, _ = make_project(db, db_org_id)
    assert npa.index(db, altro) == {}                                   # per progetto
    npa.add(db, pid, "Facebook", "corriere", "azienda", "", "Anna")     # stesso nome, altra fonte: un'altra voce
    assert npa.index(db, pid) == {("twitter", "corriere"): "testata", ("facebook", "corriere"): "azienda"}
    assert db.query(NonPrivateAccount).filter_by(channel_key="facebook").one().note is None


def test_doppione_rifiutato_anche_se_scritto_diversamente(db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    npa.add(db, pid, "Twitter", "corriere", "testata", None, "Anna")
    with pytest.raises(npa.DuplicateAccount):
        npa.add(db, pid, "TWITTER", " @CORRIERE", "azienda", None, "Anna")
    assert db.query(NonPrivateAccount).count() == 1


@pytest.mark.parametrize("fonte,account,categoria,nota,parola", [
    ("", "corriere", "testata", None, "fonte"), ("   ", "corriere", "testata", None, "fonte"),
    ("Twitter", "", "testata", None, "account"), ("Twitter", " @ ", "testata", None, "account"),
    ("Twitter", "corriere", "", None, "categoria"), ("Twitter", "corriere", "giornale", None, "categoria"),
    ("Twitter", "corriere", None, None, "categoria"), ("Twitter", "corriere", "testata", "x" * 201, "nota"),
])
def test_voce_non_valida_rifiutata(db, db_org_id, fonte, account, categoria, nota, parola):
    pid, _ = make_project(db, db_org_id)
    with pytest.raises(npa.NonPrivateError) as exc:
        npa.add(db, pid, fonte, account, categoria, nota, "Anna")
    assert parola in str(exc.value).lower()
    assert db.query(NonPrivateAccount).count() == 0


def test_categorie_ammesse():
    assert list(npa.CATEGORIES) == ["testata", "azienda", "istituzione", "associazione", "altro"]


# --- caricamento dei dati: il «tipo di account» dichiarato dalla fonte ---------------------------------

def test_intestazioni_del_tipo_di_account_riconosciute():
    from app.ingest.ai.mapping_suggest import FakeMappingSuggester
    from app.ingest.mapping import propose_mapping
    from app.ingest.normalize import FIELD_DESCRIPTIONS, FIELD_TYPES
    intestazioni = ["Author Type", "Account Type", "Tipo account", "Tipo autore", "User Type", "AuthorType",
                    "account_type", "Tipo di account"]
    for h in intestazioni:
        m = {p.column: p.canonical_field for p in
             propose_mapping([h, "Author", "Message"], [], suggester=FakeMappingSuggester({}))}
        assert m[h] == "author_type", h
        assert m["Author"] == "author_handle" and m["Message"] == "text", h
    assert FIELD_TYPES["author_type"] == "str" and "non privat" in FIELD_DESCRIPTIONS["author_type"].lower()


def test_il_tipo_di_account_non_ruba_le_colonne_vicine():
    from app.ingest.ai.mapping_suggest import FakeMappingSuggester
    from app.ingest.mapping import propose_mapping
    intestazioni = ["Author", "Author Name", "Account", "Account Name", "Media Type", "Content Type", "Type",
                    "Tipo contenuto", "Nome autore", "Page Type"]
    con = {p.column: p.canonical_field for p in propose_mapping(intestazioni, [], suggester=FakeMappingSuggester({}))}
    assert "author_type" not in con.values()


def test_il_tipo_di_account_arriva_fino_al_contenuto(client, db, db_org_id):
    pid = client.post("/projects", json={"name": "Tipi", "kind": "reptech"}).json()["id"]
    testo = ("Id,Author,Message,Date,Channel,Account Type\n"
             "1,anna,conto bloccato,2026-05-04 09:00,Twitter,\n"
             "2,negozio,conto aziendale bloccato,2026-05-04 10:00,Twitter,Business\n")
    prev = client.post(f"/projects/{pid}/ingest/preview", files={"files": ("t.csv", testo.encode(), "text/csv")}).json()
    fp = prev["files"][0]
    mapping = {x["column"]: x["canonical_field"] for x in fp["proposed_mapping"] if x["canonical_field"]}
    assert mapping["Account Type"] == "author_type"
    client.post(f"/projects/{pid}/ingest/confirm",
                json={"upload_id": prev["upload_id"], "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping}]})
    from app.models import Mention
    db.expire_all()
    assert {m.author_handle: m.author_type for m in db.query(Mention).filter_by(project_id=pid)} == \
        {"anna": None, "negozio": "Business"}
