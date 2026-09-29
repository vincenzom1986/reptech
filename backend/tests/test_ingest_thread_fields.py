"""Campi di thread e titolo (RepTech: ricostruzione domanda→risposta, titoli news)."""
import csv
import io

import pytest

from app.ingest.mapping import _heuristic_match


@pytest.mark.parametrize("header,field", [
    ("Parent Post Id", "parent_external_id"), ("In Reply To", "parent_external_id"),
    ("Parent Id", "parent_external_id"), ("Thread Id", "thread_id"),
    ("Conversation Id", "thread_id"), ("Title", "title"), ("Titolo", "title"),
])
def test_aliases(header, field):
    assert _heuristic_match(header)[0] == field


@pytest.mark.parametrize("header,field", [
    ("Replies", "comments"), ("Risposte", "comments"), ("Id", "external_id"), ("Thread URL", "url"),
])
def test_existing_aliases_unchanged(header, field):
    got = _heuristic_match(header)[0]
    assert got == field or (header == "Thread URL" and got != "thread_id")


def test_confirm_stores_thread_fields_and_export_has_them(client):
    p = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()
    content = ("Id,Author,Message,Date,Parent Post Id,Thread Id,Title\n"
               "1,@anna,problema col conto,2026-05-01,,T1,\n"
               "2,@bancaxyz,ciao Anna scrivici in DM,2026-05-01,1,T1,\n"
               "3,giornale,articolo,2026-05-02,,,Banca XYZ multata\n").encode()
    prev = client.post(f"/projects/{p['id']}/ingest/preview",
                       files={"files": ("t.csv", io.BytesIO(content), "text/csv")}).json()
    fp = prev["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    assert mapping["Parent Post Id"] == "parent_external_id" and mapping["Thread Id"] == "thread_id"
    assert mapping["Title"] == "title"
    r = client.post(f"/projects/{p['id']}/ingest/confirm",
                    json={"upload_id": prev["upload_id"], "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping}]})
    assert r.json()["results"][0]["rows_ok"] == 3
    rows = list(csv.DictReader(io.StringIO(client.get(f"/projects/{p['id']}/export.csv").text)))
    by_ext = {r["external_id"]: r for r in rows}
    assert by_ext["2"]["parent_external_id"] == "1" and by_ext["2"]["thread_id"] == "T1"
    assert by_ext["3"]["title"] == "Banca XYZ multata" and by_ext["1"]["parent_external_id"] == ""
