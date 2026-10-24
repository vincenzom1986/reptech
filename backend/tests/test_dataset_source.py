"""Every dataset records the tool it came from: detected at preview, set by the API pull,
and backfilled for rows imported before the detection existed."""

import io

from sqlalchemy.orm import sessionmaker

from app.migrations_support import backfill_dataset_source_tool
from app.models import Dataset, Mention, Project

SPRINKLR_CSV = (
    b"UniversalMessageId,SocialNetwork,SenderScreenName,Message,CreatedTime,Permalink\n"
    b"1,TWITTER,@joe,love it,2026-05-01,https://x.com/joe/1\n"
)
GENERIC_CSV = b"Author,Message,Likes,Date\n@joe,love it,5,2026-05-01\n"


def _preview(client, project_id, name, payload):
    r = client.post(f"/projects/{project_id}/ingest/preview",
                    files={"files": (name, io.BytesIO(payload), "text/csv")})
    assert r.status_code == 200
    return r.json()


def test_preview_detects_sprinklr_and_confirm_keeps_it(client):
    project = client.post("/projects", json={"name": "Src"}).json()
    body = _preview(client, project["id"], "stream.csv", SPRINKLR_CSV)
    fp = body["files"][0]
    assert fp["source_tool"] == "sprinklr"

    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    r = client.post(f"/projects/{project['id']}/ingest/confirm", json={
        "upload_id": body["upload_id"],
        "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping}],
    })
    assert r.status_code == 200
    ds = client.get(f"/projects/{project['id']}/datasets").json()
    assert ds[0]["source_tool"] == "sprinklr"
    csv = client.get(f"/projects/{project['id']}/export.csv").content.decode("utf-8-sig")
    header, first = csv.splitlines()[:2]
    assert first.split(",")[header.split(",").index("source_tool")] == "sprinklr"


def test_preview_leaves_generic_export_unknown(client):
    project = client.post("/projects", json={"name": "Generic"}).json()
    fp = _preview(client, project["id"], "export.csv", GENERIC_CSV)["files"][0]
    assert fp["source_tool"] is None


def test_api_pull_marks_dataset_as_brandwatch(client, db, monkeypatch):
    from app.ingest.sources.brandwatch import FakeBrandwatchClient
    monkeypatch.setattr("app.api.brandwatch.login_with_password", lambda e, p: "tok")
    client.put("/me/brandwatch-token", json={"email": "u@example.com", "password": "pw"})
    monkeypatch.setattr("app.api.brandwatch.BrandwatchClient", lambda token: FakeBrandwatchClient([
        {"resourceId": "1", "snippet": "hi", "pageTypeName": "Twitter", "author": "u1",
         "date": "2026-01-15T10:00:00.000+0000"},
    ]))
    project = client.post("/projects", json={"name": "BW"}).json()
    r = client.post(f"/projects/{project['id']}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2, "start_date": "2026-01-01", "end_date": "2026-01-31"})
    assert r.status_code == 202
    ds = client.get(f"/projects/{project['id']}/datasets").json()
    assert ds[0]["source_tool"] == "brandwatch"


def test_backfill_from_filename_and_raw_keys(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Old", org_id=db_org_id)
        s.add(p)
        s.flush()
        pull = Dataset(project_id=p.id, filename="brandwatch:1:2026-09-01:2026-09-30")
        tiktok = Dataset(project_id=p.id, filename="dataset_tiktok.json")
        generic = Dataset(project_id=p.id, filename="export.csv")
        labelled = Dataset(project_id=p.id, filename="x.json", source_tool="Apify")
        s.add_all([pull, tiktok, generic, labelled])
        s.flush()
        s.add_all([
            Mention(project_id=p.id, dataset_id=tiktok.id, text="a",
                    raw={"id": "1", "diggCount": 3, "playCount": 9, "authorMeta.name": "x", "webVideoUrl": "u"}),
            Mention(project_id=p.id, dataset_id=generic.id, text="b", raw={"Author": "a", "Message": "b"}),
            Mention(project_id=p.id, dataset_id=labelled.id, text="c", raw={"diggCount": 1, "playCount": 2}),
        ])
        s.commit()
        ids = (pull.id, tiktok.id, generic.id, labelled.id)

    with db_engine.begin() as conn:
        assert backfill_dataset_source_tool(conn) == {"brandwatch": 1, "apify": 1}
        assert backfill_dataset_source_tool(conn) == {}  # idempotent

    with S() as s:
        tools = [s.get(Dataset, i).source_tool for i in ids]
        mention_tools = {m.text: m.source_tool for m in s.query(Mention)}
    assert tools == ["brandwatch", "apify", None, "Apify"]
    assert mention_tools == {"a": "apify", "b": None, "c": "Apify"}
