import io

from app.api.ingest import get_mapping_suggester
from app.main import app
from app.models import Dataset, Organization, Project

# Colonne senza alias riconoscibile: restano "unmapped" e mancano i campi chiave.
CSV = b"Colx,Coly,Colz\nciao a tutti,@joe,2026-05-01\n"


class SpySuggester:
    def __init__(self, mapping):
        self.mapping = mapping
        self.calls = 0
        self.unresolved_seen = None

    def suggest(self, headers, sample_rows, unresolved, db=None, org_id=None):
        self.calls += 1
        self.unresolved_seen = list(unresolved)
        return {c: self.mapping.get(c) for c in unresolved}


def _preview(client, project_id, data=CSV):
    r = client.post(
        f"/projects/{project_id}/ingest/preview",
        files={"files": ("export.csv", io.BytesIO(data), "text/csv")},
    )
    assert r.status_code == 200, r.text
    return r.json()["files"][0]


def test_preview_never_calls_suggester(client):
    spy = SpySuggester({"Colx": "text"})
    app.dependency_overrides[get_mapping_suggester] = lambda: spy
    pid = client.post("/projects", json={"name": "P"}).json()["id"]
    fp = _preview(client, pid)
    assert spy.calls == 0
    fields = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"]}
    sources = {c["source"] for c in fp["proposed_mapping"] if c["canonical_field"] is None}
    assert fields["Colx"] is None and sources == {"unmapped"}


def test_ai_mapping_endpoint_maps_only_unresolved(client):
    spy = SpySuggester({"Colx": "text", "Coly": "author_handle", "Colz": "not_a_field"})
    app.dependency_overrides[get_mapping_suggester] = lambda: spy
    pid = client.post("/projects", json={"name": "P"}).json()["id"]
    fp = _preview(client, pid)
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"]}
    mapping["Coly"] = "channel"  # scelta dell'utente: non va toccata
    r = client.post(
        f"/projects/{pid}/ingest/datasets/{fp['dataset_id']}/ai-mapping",
        json={"mapping": mapping},
    )
    assert r.status_code == 200, r.text
    assert spy.unresolved_seen == ["Colx", "Colz"]
    out = {p["column"]: p for p in r.json()}
    assert set(out) == {"Colx"}  # campo invalido scartato, Coly mai richiesta
    assert out["Colx"]["canonical_field"] == "text"
    assert out["Colx"]["source"] == "ai"
    assert out["Colx"]["confidence"] == 0.6


def test_ai_mapping_404_other_project(client, db):
    other = Organization(name="Other")
    db.add(other)
    db.flush()
    proj = Project(name="X", org_id=other.id)
    db.add(proj)
    db.flush()
    ds = Dataset(project_id=proj.id, filename="a.csv", status="preview", file_format="csv")
    db.add(ds)
    db.commit()
    mine = client.post("/projects", json={"name": "P"}).json()["id"]
    # progetto altrui -> 404 (isolamento org)
    assert client.post(f"/projects/{proj.id}/ingest/datasets/{ds.id}/ai-mapping",
                       json={"mapping": {}}).status_code == 404
    # dataset altrui con il MIO progetto -> 404
    assert client.post(f"/projects/{mine}/ingest/datasets/{ds.id}/ai-mapping",
                       json={"mapping": {}}).status_code == 404


def test_ai_mapping_404_when_not_preview(client, db):
    pid = client.post("/projects", json={"name": "P"}).json()["id"]
    fp = _preview(client, pid)
    ds = db.get(Dataset, fp["dataset_id"])
    ds.status = "done"
    db.commit()
    r = client.post(f"/projects/{pid}/ingest/datasets/{fp['dataset_id']}/ai-mapping",
                    json={"mapping": {"Colx": None}})
    assert r.status_code == 404


def test_ai_mapping_409_when_off(client, ai_off):
    spy = SpySuggester({"Colx": "text"})
    app.dependency_overrides[get_mapping_suggester] = lambda: spy
    pid = client.post("/projects", json={"name": "P"}).json()["id"]
    fp = _preview(client, pid)
    r = client.post(f"/projects/{pid}/ingest/datasets/{fp['dataset_id']}/ai-mapping",
                    json={"mapping": {"Colx": None}})
    assert r.status_code == 409
    assert r.json()["code"] == "ai_disabled"
    assert spy.calls == 0


def test_ai_mapping_provider_error_is_502(client):
    class Boom:
        def suggest(self, *a, **k):
            raise RuntimeError("provider down")
    app.dependency_overrides[get_mapping_suggester] = lambda: Boom()
    pid = client.post("/projects", json={"name": "P"}).json()["id"]
    fp = _preview(client, pid)
    r = client.post(f"/projects/{pid}/ingest/datasets/{fp['dataset_id']}/ai-mapping",
                    json={"mapping": {"Colx": None}})
    assert r.status_code == 502
    assert r.json()["detail"] == "Suggerimento AI non disponibile"


def test_ai_mapping_unavailable_error_propagates_409(client):
    from app.ai.errors import NoProviderConfiguredError

    class NoKey:
        def suggest(self, *a, **k):
            raise NoProviderConfiguredError()
    app.dependency_overrides[get_mapping_suggester] = lambda: NoKey()
    pid = client.post("/projects", json={"name": "P"}).json()["id"]
    fp = _preview(client, pid)
    r = client.post(f"/projects/{pid}/ingest/datasets/{fp['dataset_id']}/ai-mapping",
                    json={"mapping": {"Colx": None}})
    assert r.status_code == 409
    assert r.json()["code"] == "no_provider"
