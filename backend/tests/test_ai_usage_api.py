from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy.orm import sessionmaker

from app.models import AiModelPrice, AiUsage, AuditEvent, Organization, Session as DbSession, User
from app.security.passwords import hash_password
from app.security.tokens import new_token

MODEL = "openrouter/deepseek/deepseek-chat"


def _login(c, auth_org):
    c.cookies.set("ri_session", auth_org["cookie"])
    return c


def _user(db_engine, org_id, role, email):
    with sessionmaker(bind=db_engine)() as s:
        u = User(org_id=org_id, email=email, password_hash=hash_password("x"), name=role,
                 role=role, email_verified=True)
        s.add(u); s.flush()
        plain, h = new_token()
        s.add(DbSession(user_id=u.id, token_hash=h, expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
        s.commit()
        return plain


def _usage(db_engine, org_id, *, feature="insight", model=MODEL, tin=1000, tout=500,
           cost="0.001", status="ok", at=None, project_id=None):
    with sessionmaker(bind=db_engine)() as s:
        s.add(AiUsage(org_id=org_id, project_id=project_id, feature=feature, model=model,
                      tokens_in=tin, tokens_out=tout, status=status,
                      cost_eur=None if cost is None else Decimal(cost),
                      created_at=at or datetime.now(timezone.utc).replace(tzinfo=None)))
        s.commit()


def test_summary_groups_by_feature_and_model(raw_client, auth_org, db_engine):
    c = _login(raw_client, auth_org)
    o = auth_org["org_id"]
    _usage(db_engine, o, feature="insight", model=MODEL, cost="0.010000")
    _usage(db_engine, o, feature="insight", model=MODEL, cost="0.020000")
    _usage(db_engine, o, feature="ask", model="openai/gpt-4o-mini", cost=None, tin=10, tout=5)
    j = c.get("/ai/usage/summary").json()
    assert j["total_eur"] == 0.03
    assert j["calls"] == 3 and j["unpriced_calls"] == 1
    assert j["tokens_in"] == 2010 and j["tokens_out"] == 1005
    bf = {r["feature"]: r for r in j["by_feature"]}
    assert bf["insight"] == {"feature": "insight", "calls": 2, "tokens_in": 2000, "tokens_out": 1000,
                             "cost_eur": 0.03}
    assert bf["ask"]["cost_eur"] is None
    bm = {r["model"]: r for r in j["by_model"]}
    assert bm[MODEL]["calls"] == 2 and bm[MODEL]["cost_eur"] == 0.03
    assert len(j["recent"]) == 3
    assert set(j["recent"][0]) == {"created_at", "feature", "model", "project_id", "tokens_in",
                                   "tokens_out", "cost_eur", "status"}
    assert j["cap_eur"] is None and j["cap_mode"] == "warn"
    assert len(j["month"]) == 7


def test_summary_isolated_per_org(raw_client, auth_org, db_engine):
    with sessionmaker(bind=db_engine)() as s:
        other = Organization(name="Altra"); s.add(other); s.commit()
        other_id = other.id
    _usage(db_engine, other_id, cost="9.000000")
    _usage(db_engine, auth_org["org_id"], cost="0.500000")
    j = _login(raw_client, auth_org).get("/ai/usage/summary").json()
    assert j["total_eur"] == 0.5 and j["calls"] == 1 and len(j["recent"]) == 1


def test_summary_month_boundary_rome(raw_client, auth_org, db_engine):
    o = auth_org["org_id"]
    # 30 sett 22:30 UTC = 1 ott 00:30 a Roma -> ottobre; 30 sett 21:59 UTC = 30 sett 23:59 Roma
    _usage(db_engine, o, cost="1.000000", at=datetime(2026, 9, 30, 22, 30))
    _usage(db_engine, o, cost="2.000000", at=datetime(2026, 9, 30, 21, 59))
    c = _login(raw_client, auth_org)
    assert c.get("/ai/usage/summary?month=2026-10").json()["total_eur"] == 1.0
    assert c.get("/ai/usage/summary?month=2026-09").json()["total_eur"] == 2.0


@pytest.mark.parametrize("bad", ["2026-13", "2026-1", "abc", "2026-00", "202610", "2026-10-01"])
def test_summary_month_validation(raw_client, auth_org, bad):
    assert _login(raw_client, auth_org).get(f"/ai/usage/summary?month={bad}").status_code == 422


def test_summary_future_month_empty(raw_client, auth_org, db_engine):
    _usage(db_engine, auth_org["org_id"])
    j = _login(raw_client, auth_org).get("/ai/usage/summary?month=2099-01").json()
    assert j["total_eur"] == 0 and j["calls"] == 0 and j["recent"] == [] and j["by_model"] == []


def test_summary_error_rows_excluded_from_total(raw_client, auth_org, db_engine):
    o = auth_org["org_id"]
    _usage(db_engine, o, cost="0.250000")
    _usage(db_engine, o, cost=None, status="error", tin=7, tout=0)
    j = _login(raw_client, auth_org).get("/ai/usage/summary").json()
    assert j["total_eur"] == 0.25 and j["calls"] == 2 and j["unpriced_calls"] == 0
    err = [r for r in j["recent"] if r["status"] == "error"]
    assert len(err) == 1 and err[0]["cost_eur"] is None


def test_recent_limited_to_20_newest_first(raw_client, auth_org, db_engine):
    o = auth_org["org_id"]
    base = datetime.now(timezone.utc).replace(tzinfo=None)
    for i in range(25):
        _usage(db_engine, o, tin=i, at=base - timedelta(seconds=30 - i))
    r = _login(raw_client, auth_org).get("/ai/usage/summary").json()["recent"]
    assert len(r) == 20 and r[0]["tokens_in"] == 24 and r[0]["project_id"] is None


def test_member_and_anonymous_forbidden(raw_client, auth_org, db_engine):
    assert raw_client.get("/ai/usage/summary").status_code == 401
    assert raw_client.get("/ai/prices").status_code == 401
    raw_client.cookies.set("ri_session", _user(db_engine, auth_org["org_id"], "member", "m@t.io"))
    assert raw_client.get("/ai/usage/summary").status_code == 403
    assert raw_client.get("/ai/prices").status_code == 403


def test_prices_crud_owner_only(raw_client, auth_org, db_engine):
    c = _login(raw_client, auth_org)
    body = {"input_eur_per_mtok": 0.25, "output_eur_per_mtok": 1.1}
    r = c.put("/ai/prices/anthropic/claude-sonnet-4-6", json=body)
    assert r.status_code == 200
    assert r.json()["model"] == "anthropic/claude-sonnet-4-6"
    assert r.json()["input_eur_per_mtok"] == 0.25 and r.json()["output_eur_per_mtok"] == 1.1
    lst = c.get("/ai/prices").json()
    ids = [p["model"] for p in lst]
    assert ids.count("anthropic/claude-sonnet-4-6") == 1
    sonnet = next(p for p in lst if p["model"] == "anthropic/claude-sonnet-4-6")
    assert sonnet["input_eur_per_mtok"] == 0.25 and sonnet["updated_at"]
    unpriced = next(p for p in lst if p["model"] == "openai/gpt-4o")
    assert {k: unpriced[k] for k in ("model", "input_eur_per_mtok", "output_eur_per_mtok", "updated_at")} == {
        "model": "openai/gpt-4o", "input_eur_per_mtok": None, "output_eur_per_mtok": None, "updated_at": None}
    assert {"list_input_usd_per_mtok", "list_output_usd_per_mtok", "list_source"} <= set(unpriced)
    # admin: legge, non modifica
    c.cookies.set("ri_session", _user(db_engine, auth_org["org_id"], "admin", "a@t.io"))
    assert c.get("/ai/prices").status_code == 200
    assert c.put("/ai/prices/openai/gpt-4o", json=body).status_code == 403
    assert c.delete("/ai/prices/anthropic/claude-sonnet-4-6").status_code == 403
    # owner elimina
    c.cookies.set("ri_session", auth_org["cookie"])
    assert c.delete("/ai/prices/anthropic/claude-sonnet-4-6").status_code == 204
    sonnet = next(p for p in c.get("/ai/prices").json() if p["model"] == "anthropic/claude-sonnet-4-6")
    assert sonnet["input_eur_per_mtok"] is None
    with sessionmaker(bind=db_engine)() as s:
        evs = s.query(AuditEvent).filter_by(event="ai.prices").all()
    assert len(evs) == 2 and all(e.org_id == auth_org["org_id"] for e in evs)
    assert "key" not in str(evs[0].detail).lower()


def test_model_with_slashes_in_path(raw_client, auth_org, db_engine):
    c = _login(raw_client, auth_org)
    r = c.put(f"/ai/prices/{MODEL}", json={"input_eur_per_mtok": 0.3, "output_eur_per_mtok": 0.9})
    assert r.status_code == 200 and r.json()["model"] == MODEL
    with sessionmaker(bind=db_engine)() as s:
        assert s.get(AiModelPrice, (auth_org["org_id"], MODEL)) is not None
    custom = "openrouter/x/y/z"
    assert c.put(f"/ai/prices/{custom}", json={"input_eur_per_mtok": 1, "output_eur_per_mtok": 2}).status_code == 200
    assert custom in [p["model"] for p in c.get("/ai/prices").json()]
    assert c.delete(f"/ai/prices/{MODEL}").status_code == 204


@pytest.mark.parametrize("body", [
    {"input_eur_per_mtok": -1, "output_eur_per_mtok": 1},
    {"input_eur_per_mtok": 1, "output_eur_per_mtok": 1000.01},
    {"input_eur_per_mtok": 1},
    {"input_eur_per_mtok": "NaN", "output_eur_per_mtok": 1},
    {"input_eur_per_mtok": "Infinity", "output_eur_per_mtok": 1},
])
def test_price_bounds_422(raw_client, auth_org, body):
    c = _login(raw_client, auth_org)
    assert c.put(f"/ai/prices/{MODEL}", json=body).status_code == 422
    assert c.put(f"/ai/prices/{MODEL}", content='{"input_eur_per_mtok": NaN, "output_eur_per_mtok": 1}',
                 headers={"content-type": "application/json"}).status_code == 422


def test_price_bounds_edges_accepted(raw_client, auth_org):
    c = _login(raw_client, auth_org)
    assert c.put(f"/ai/prices/{MODEL}", json={"input_eur_per_mtok": 0, "output_eur_per_mtok": 1000}).status_code == 200


def test_prices_isolated_per_org(raw_client, auth_org, db_engine):
    with sessionmaker(bind=db_engine)() as s:
        other = Organization(name="Altra"); s.add(other); s.flush()
        s.add(AiModelPrice(org_id=other.id, model=MODEL, input_eur_per_mtok=5, output_eur_per_mtok=6))
        s.commit()
    row = next(p for p in _login(raw_client, auth_org).get("/ai/prices").json() if p["model"] == MODEL)
    assert row["input_eur_per_mtok"] is None


def test_delete_missing_price_is_204_idempotent(raw_client, auth_org):
    assert _login(raw_client, auth_org).delete(f"/ai/prices/{MODEL}").status_code == 204


def test_price_change_not_retroactive(raw_client, auth_org, db_engine, monkeypatch):
    from app.ai.usage import record_usage
    c = _login(raw_client, auth_org)
    o = auth_org["org_id"]
    c.put(f"/ai/prices/{MODEL}", json={"input_eur_per_mtok": 1, "output_eur_per_mtok": 2})
    record_usage(db_engine, org_id=o, model=MODEL, tokens_in=1_000_000, tokens_out=0,
                 estimated=False, status="ok", feature="insight")
    assert c.get("/ai/usage/summary").json()["total_eur"] == 1.0
    c.put(f"/ai/prices/{MODEL}", json={"input_eur_per_mtok": 10, "output_eur_per_mtok": 20})
    assert c.get("/ai/usage/summary").json()["total_eur"] == 1.0
    record_usage(db_engine, org_id=o, model=MODEL, tokens_in=1_000_000, tokens_out=0,
                 estimated=False, status="ok", feature="insight")
    assert c.get("/ai/usage/summary").json()["total_eur"] == 11.0
    c.delete(f"/ai/prices/{MODEL}")
    assert c.get("/ai/usage/summary").json()["total_eur"] == 11.0


# ---------------------------------------------------------------- fix round 1
@pytest.mark.parametrize("bad", ["0000-01", "0001-01", "9999-12", "1999-12", "2101-01"])
def test_month_year_range_422(raw_client, auth_org, bad):
    assert _login(raw_client, auth_org).get(f"/ai/usage/summary?month={bad}").status_code == 422


@pytest.mark.parametrize("ok", ["2000-01", "2100-12"])
def test_month_year_range_edges_ok(raw_client, auth_org, ok):
    assert _login(raw_client, auth_org).get(f"/ai/usage/summary?month={ok}").status_code == 200


def test_sanitize_nonfinite_pure():
    from app.main import _sanitize_nonfinite
    nan, inf = float("nan"), float("inf")
    out = _sanitize_nonfinite({"a": [nan, {"b": -inf}], "c": (inf, 1.5, "x", None, 3)})
    assert out == {"a": ["nan", {"b": "-inf"}], "c": ["inf", 1.5, "x", None, 3]}


def test_raw_nan_bodies_give_422(raw_client, auth_org):
    c = _login(raw_client, auth_org)
    h = {"content-type": "application/json"}
    for body in ('{"input_eur_per_mtok": NaN}',
                 '{"input_eur_per_mtok": [NaN], "output_eur_per_mtok": 1}',
                 '{"input_eur_per_mtok": {"x": Infinity}, "output_eur_per_mtok": 1}'):
        r = c.put(f"/ai/prices/{MODEL}", content=body, headers=h)
        assert r.status_code == 422, body


def test_normal_422_body_unchanged(raw_client, auth_org):
    r = _login(raw_client, auth_org).put(f"/ai/prices/{MODEL}", json={"input_eur_per_mtok": -1,
                                                                      "output_eur_per_mtok": 1})
    j = r.json()
    assert j["detail"] == "Dati non validi — «input_eur_per_mtok»: valore troppo basso"
    assert j["errors"][0]["input"] == -1 and j["errors"][0]["type"] == "greater_than_equal"


def test_price_model_param_length(raw_client, auth_org):
    c = _login(raw_client, auth_org)
    body = {"input_eur_per_mtok": 1, "output_eur_per_mtok": 1}
    assert c.put("/ai/prices/" + "a" * 201, json=body).status_code == 422
    assert c.put("/ai/prices/" + "a" * 200, json=body).status_code == 200
    assert c.put("/ai/prices/%20", json=body).status_code == 422
    assert c.delete("/ai/prices/" + "a" * 201).status_code == 422


def test_member_cannot_write_prices(raw_client, auth_org, db_engine):
    raw_client.cookies.set("ri_session", _user(db_engine, auth_org["org_id"], "member", "mm@t.io"))
    body = {"input_eur_per_mtok": 1, "output_eur_per_mtok": 1}
    assert raw_client.put(f"/ai/prices/{MODEL}", json=body).status_code == 403
    assert raw_client.delete(f"/ai/prices/{MODEL}").status_code == 403
