def test_project_kind_default_listening(client):
    r = client.post("/projects", json={"name": "P"})
    assert r.status_code in (200, 201) and r.json()["kind"] == "listening"


def test_create_reptech_project_and_list(client):
    r = client.post("/projects", json={"name": "RT", "kind": "reptech"})
    assert r.json()["kind"] == "reptech"
    assert {p["kind"] for p in client.get("/projects").json()} == {"reptech"}


def test_invalid_kind_rejected(client):
    assert client.post("/projects", json={"name": "X", "kind": "banca"}).status_code == 422
