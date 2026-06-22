def test_schema_fields_lists_canonical_fields(client):
    resp = client.get("/schema/fields")
    assert resp.status_code == 200
    body = resp.json()
    fields = {f["field"] for f in body}
    assert "author_handle" in fields
    assert "sentiment" in fields
    sample = next(f for f in body if f["field"] == "sentiment")
    assert sample["type"] == "sentiment"
    assert sample["description"]
