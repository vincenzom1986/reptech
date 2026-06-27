from sqlalchemy.orm import sessionmaker
from app.models import Organization, Project


def _other_org_project(db_engine):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        o = Organization(name="Other"); s.add(o); s.flush()
        p = Project(name="secret", org_id=o.id); s.add(p); s.commit()
        return p.id


def test_cannot_access_other_org_project(auth_client, db_engine):
    pid = _other_org_project(db_engine)
    # endpoint rappresentativi devono dare 404 (non 200, non 500)
    for url in (f"/projects/{pid}/analytics/summary", f"/projects/{pid}/mentions",
                f"/projects/{pid}/themes", f"/projects/{pid}/export.csv"):
        assert auth_client.get(url).status_code == 404


def test_list_projects_only_own_org(auth_client, auth_org, db_engine):
    _other_org_project(db_engine)
    # crea un progetto nella propria org
    auth_client.post("/projects", json={"name": "mine"})
    ids = [p["id"] for p in auth_client.get("/projects").json()]
    # nessun id dell'altra org
    assert all(auth_client.get(f"/projects/{i}/mentions").status_code == 200 for i in ids)


def test_real_cookie_enforces_org(raw_client, auth_org, db_engine):
    # raw_client NON sovrascrive get_current_user: esercita il vero
    # cookie → session → org_id. auth_org ha creato org + owner + sessione reale.
    raw_client.cookies.set("ri_session", auth_org["cookie"])
    # un progetto in un'ALTRA org deve dare 404 via il vero get_current_user → _require_project
    other_pid = _other_org_project(db_engine)
    assert raw_client.get(f"/projects/{other_pid}/mentions").status_code == 404
    # senza cookie → 401 (auth reale richiesta)
    raw_client.cookies.clear()
    assert raw_client.get(f"/projects/{other_pid}/mentions").status_code == 401
