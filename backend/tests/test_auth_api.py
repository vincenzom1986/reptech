def test_register_verify_login_me_logout(client):
    r = client.post("/auth/register", json={"email": "A@Acme.io", "password": "secret123", "org_name": "Acme"})
    assert r.status_code == 200
    link = r.json()["dev_link"]                          # console sender → dev_link col token
    token = link.rsplit("token=", 1)[1]
    assert client.post("/auth/verify", json={"token": token}).status_code == 200
    # login non verificato fallirebbe; ora è verificato
    r = client.post("/auth/login", json={"email": "a@acme.io", "password": "secret123"})
    assert r.status_code == 200
    me = client.get("/auth/me").json()
    assert me["user"]["email"] == "a@acme.io" and me["org"]["name"] == "Acme" and me["user"]["role"] == "owner"
    assert client.post("/auth/logout").status_code == 200
    assert client.get("/auth/me").status_code == 401


def test_login_unverified_403(client):
    client.post("/auth/register", json={"email": "u@x.io", "password": "secret123", "org_name": "X"})
    assert client.post("/auth/login", json={"email": "u@x.io", "password": "secret123"}).status_code == 403


def test_login_bad_password_401(client):
    client.post("/auth/register", json={"email": "u@x.io", "password": "secret123", "org_name": "X"})
    assert client.post("/auth/login", json={"email": "u@x.io", "password": "nope"}).status_code in (401, 403)
