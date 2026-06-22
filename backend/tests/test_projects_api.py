def test_create_and_list_projects(client):
    resp = client.post("/projects", json={"name": "Brand X", "description": "Q2 launch"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["id"] > 0
    assert body["name"] == "Brand X"
    assert body["description"] == "Q2 launch"

    listing = client.get("/projects")
    assert listing.status_code == 200
    names = [p["name"] for p in listing.json()]
    assert "Brand X" in names
