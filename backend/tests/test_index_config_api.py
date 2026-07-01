def test_get_index_config_seeds_defaults(client):
    project = client.post("/projects", json={"name": "P"}).json()
    resp = client.get(f"/projects/{project['id']}/index-config")
    assert resp.status_code == 200
    cfg = resp.json()["config"]
    assert cfg["visibility_weights"]["reach"] == 0.40
    assert cfg["authority_weighting"] is True


def test_put_index_config_updates(client):
    project = client.post("/projects", json={"name": "P"}).json()
    new = {
        "visibility_weights": {"reach": 0.5, "volume": 0.2, "audience": 0.2, "amplification": 0.1},
        "use_engagement_fallback": False,
        "authority_weighting": False,
    }
    resp = client.put(f"/projects/{project['id']}/index-config", json={"config": new})
    assert resp.status_code == 200
    assert resp.json()["config"]["visibility_weights"]["reach"] == 0.5
    again = client.get(f"/projects/{project['id']}/index-config").json()
    assert again["config"]["use_engagement_fallback"] is False


def test_put_index_config_rejects_bad_weights(client):
    project = client.post("/projects", json={"name": "P"}).json()
    bad = {"visibility_weights": {"reach": 0.9, "volume": 0.9, "audience": 0.0, "amplification": 0.0},
           "use_engagement_fallback": True, "authority_weighting": True}
    resp = client.put(f"/projects/{project['id']}/index-config", json={"config": bad})
    assert resp.status_code == 422


def test_index_config_rejects_bad_peak_sensitivity(client, db_engine, db_org_id):
    from sqlalchemy.orm import sessionmaker
    from app.models import Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.commit(); pid = p.id
    r = client.put(f"/projects/{pid}/index-config", json={"config": {
        "visibility_weights": {"reach": 0.4, "volume": 0.25, "audience": 0.2, "amplification": 0.15},
        "use_engagement_fallback": True, "authority_weighting": True, "peak_sensitivity": -1,
    }})
    assert r.status_code == 422


def test_index_config_accepts_influencer_weights(client):
    project = client.post("/projects", json={"name": "P"}).json()
    cfg = {"visibility_weights": {"reach": 0.4, "volume": 0.25, "audience": 0.2, "amplification": 0.15},
           "use_engagement_fallback": True, "authority_weighting": True,
           "influencer_weights": {"followers": 0.7, "interactions": 0.3}}
    r = client.put(f"/projects/{project['id']}/index-config", json={"config": cfg})
    assert r.status_code == 200
    assert r.json()["config"]["influencer_weights"]["followers"] == 0.7


def test_index_config_rejects_bad_influencer_weights(client):
    project = client.post("/projects", json={"name": "P"}).json()
    cfg = {"visibility_weights": {"reach": 0.4, "volume": 0.25, "audience": 0.2, "amplification": 0.15},
           "use_engagement_fallback": True, "authority_weighting": True,
           "influencer_weights": {"followers": 0.7, "interactions": 0.7}}  # somma 1.4
    r = client.put(f"/projects/{project['id']}/index-config", json={"config": cfg})
    assert r.status_code == 422
